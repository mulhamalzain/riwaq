"""Transfers between branches (M11.7, PRD 13.5 «التحويلات بين الفروع: طلب ← إرسال ← استلام»).
A request lists products and quantities. Sending writes them out of the source branch; receiving
writes what actually arrived into the destination, and the shortage stays on the line."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.recipes import MAX_QTY, _product, fefo
from app.pos.router import resolve_branch

router = APIRouter(prefix="/api/v1", tags=["transfers"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]

PLAIN = "select * from transfers where id=:id"
LOCKED = "select * from transfers where id=:id for update"


class LineIn(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=MAX_QTY)


class TransferIn(BaseModel):
    from_branch_id: uuid.UUID
    to_branch_id: uuid.UUID
    lines: list[LineIn] = Field(min_length=1, max_length=100)


class CancelIn(BaseModel):
    reason: str = Field(max_length=200)


class ReceiveIn(BaseModel):
    """No lines: everything sent arrived."""

    lines: list[LineIn] | None = Field(default=None, max_length=100)


async def _transfer(db: AsyncSession, transfer_id: uuid.UUID, lock: bool = False) -> Any:
    row = (await db.execute(text(LOCKED if lock else PLAIN), {"id": transfer_id})).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def transfer_payload(db: AsyncSession, transfer_id: uuid.UUID) -> dict[str, Any]:
    t = await _transfer(db, transfer_id)
    names = {
        r.id: r.name
        for r in await db.execute(
            text("select id, name from branches where id = any(:ids)"),
            {"ids": [t.from_branch_id, t.to_branch_id]},
        )
    }
    rows = await db.execute(
        text(
            "select l.product_id, p.name, p.kind = 'weighed' as by_weight, l.qty_milli, "
            "l.received_milli from transfer_lines l join products p on p.id = l.product_id "
            "where l.transfer_id=:t order by p.name"
        ),
        {"t": transfer_id},
    )
    return {
        "id": str(t.id),
        "number": int(t.number),
        "status": t.status,
        "cancel_reason": t.cancel_reason,
        "from_branch_id": str(t.from_branch_id),
        "to_branch_id": str(t.to_branch_id),
        "from_branch": names.get(t.from_branch_id),
        "to_branch": names.get(t.to_branch_id),
        "created_at": t.created_at.isoformat(),
        "lines": [
            {
                "product_id": str(r.product_id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": int(r.qty_milli),
                "received_milli": r.received_milli,
                "shortage_milli": None
                if r.received_milli is None
                else int(r.qty_milli) - int(r.received_milli),
            }
            for r in rows
        ],
    }


async def _move(
    ctx: TenantContext,
    branch: uuid.UUID,
    product: uuid.UUID,
    qty: int,
    ref: uuid.UUID,
    batch: uuid.UUID | None = None,
) -> None:
    await ctx.db.execute(
        text(
            "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, reason, "
            "ref_id, batch_id, created_by) values (:id, :t, :b, :p, :q, 'transfer', :r, :batch, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "b": branch,
            "p": product,
            "q": qty,
            "r": ref,
            "batch": batch,
            "u": ctx.principal.user_id,
        },
    )


async def _sent_parts(
    ctx: TenantContext, t: Any, product: uuid.UUID
) -> list[tuple[uuid.UUID | None, int, Any, Any]]:
    """What left the sender for this transfer, per batch (earliest expiry first, no batch last):
    (batch, qty, expires_on, lot)."""
    rows = await ctx.db.execute(
        text(
            "select l.batch_id, -sum(l.qty_milli) as qty, b.expires_on, b.lot "
            "from stock_ledger l left join stock_batches b on b.id = l.batch_id "
            "where l.ref_id = :r and l.branch_id = :br and l.product_id = :p "
            "and l.reason = 'transfer' group by l.batch_id, b.expires_on, b.lot, b.created_at "
            "order by b.expires_on nulls last, b.created_at"
        ),
        {"r": t.id, "br": t.from_branch_id, "p": product},
    )
    return [(r.batch_id, int(r.qty), r.expires_on, r.lot) for r in rows if int(r.qty) > 0]


@router.get("/transfers")
async def list_transfers(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select t.id, t.number, t.status, t.created_at, f.name as from_branch, "
            "d.name as to_branch from transfers t join branches f on f.id = t.from_branch_id "
            "join branches d on d.id = t.to_branch_id order by t.number desc limit 50"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "number": int(r.number),
                "status": r.status,
                "from_branch": r.from_branch,
                "to_branch": r.to_branch,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/transfers", status_code=201)
async def request_transfer(body: TransferIn, ctx: Editor) -> dict[str, Any]:
    source = await resolve_branch(ctx, body.from_branch_id)  # 404 for another shop's branch
    target = await resolve_branch(ctx, body.to_branch_id)
    if source == target:
        raise AppError("TRANSFER_SAME_BRANCH", status_code=422)
    seen: set[uuid.UUID] = set()
    for line in body.lines:
        if line.product_id in seen:
            raise AppError("PURCHASE_DUPLICATE", status_code=422)
        seen.add(line.product_id)
        item = await _product(ctx.db, line.product_id)
        if item.kind == "service" or not item.track_stock:
            raise AppError("STOCK_NOT_TRACKED", status_code=422)
        if item.kind != "weighed" and line.qty_milli % 1000:
            raise AppError("WHOLE_PIECES", status_code=422)
    await ctx.db.execute(
        text("select pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"{ctx.principal.tenant_id}/transfer"},
    )
    number = int(
        (
            await ctx.db.execute(text("select coalesce(max(number), 0) + 1 from transfers"))
        ).scalar_one()
    )
    transfer_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into transfers (id, tenant_id, number, from_branch_id, to_branch_id, "
            "created_by) values (:id, :t, :n, :f, :d, :u)"
        ),
        {
            "id": transfer_id,
            "t": ctx.principal.tenant_id,
            "n": number,
            "f": source,
            "d": target,
            "u": ctx.principal.user_id,
        },
    )
    for line in body.lines:
        await ctx.db.execute(
            text(
                "insert into transfer_lines (id, tenant_id, transfer_id, product_id, qty_milli) "
                "values (:id, :t, :tr, :p, :q)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "tr": transfer_id,
                "p": line.product_id,
                "q": line.qty_milli,
            },
        )
    return await transfer_payload(ctx.db, transfer_id)


@router.get("/transfers/{transfer_id}")
async def get_transfer(transfer_id: uuid.UUID, ctx: Viewer) -> dict[str, Any]:
    return await transfer_payload(ctx.db, transfer_id)


@router.post("/transfers/{transfer_id}/send")
async def send_transfer(transfer_id: uuid.UUID, ctx: Editor) -> dict[str, Any]:
    t = await _transfer(ctx.db, transfer_id, lock=True)
    if t.status != "requested":
        raise AppError("TRANSFER_CLOSED", status_code=409)
    lines = await ctx.db.execute(
        text("select product_id, qty_milli from transfer_lines where transfer_id=:t"),
        {"t": transfer_id},
    )
    for line in lines.all():
        # 2026-12-09: the goods leave from the batches that expire first, never expired ones.
        for batch, part in await fefo(
            ctx.db, t.from_branch_id, line.product_id, -int(line.qty_milli)
        ):
            await _move(ctx, t.from_branch_id, line.product_id, part, transfer_id, batch)
    await ctx.db.execute(
        text("update transfers set status='sent', sent_at=now() where id=:id"),
        {"id": transfer_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="transfer.sent",
        entity="transfer",
        entity_id=transfer_id,
        after={"number": int(t.number)},
    )
    return await transfer_payload(ctx.db, transfer_id)


@router.post("/transfers/{transfer_id}/receive")
async def receive_transfer(transfer_id: uuid.UUID, body: ReceiveIn, ctx: Editor) -> dict[str, Any]:
    t = await _transfer(ctx.db, transfer_id, lock=True)
    if t.status == "requested":
        raise AppError("TRANSFER_NOT_SENT", status_code=422)
    if t.status != "sent":
        raise AppError("TRANSFER_CLOSED", status_code=409)
    sent = {
        r.product_id: int(r.qty_milli)
        for r in await ctx.db.execute(
            text("select product_id, qty_milli from transfer_lines where transfer_id=:t"),
            {"t": transfer_id},
        )
    }
    got = dict(sent)
    if body.lines is not None:
        got = {pid: 0 for pid in sent}
        for line in body.lines:
            if line.product_id not in sent:
                raise AppError("NOT_FOUND", status_code=404)
            if line.qty_milli > sent[line.product_id]:
                raise AppError("TRANSFER_OVER_RECEIPT", status_code=422)
            got[line.product_id] = line.qty_milli
    for pid, qty in got.items():
        await ctx.db.execute(
            text(
                "update transfer_lines set received_milli=:q where transfer_id=:t and product_id=:p"
            ),
            {"q": qty, "t": transfer_id, "p": pid},
        )
        # The batches travel with the goods: same expiry and lot, opened in the receiving branch.
        for batch, part, expires_on, lot in await _sent_parts(ctx, t, pid):
            take = min(qty, part)
            if take <= 0:
                break
            new_batch = None
            if batch is not None:
                new_batch = uuid7()
                await ctx.db.execute(
                    text(
                        "insert into stock_batches (id, tenant_id, branch_id, product_id, "
                        "expires_on, lot, created_by) values (:id, :t, :b, :p, :e, :lot, :u)"
                    ),
                    {
                        "id": new_batch,
                        "t": ctx.principal.tenant_id,
                        "b": t.to_branch_id,
                        "p": pid,
                        "e": expires_on,
                        "lot": lot,
                        "u": ctx.principal.user_id,
                    },
                )
            await _move(ctx, t.to_branch_id, pid, take, transfer_id, new_batch)
            qty -= take
    await ctx.db.execute(
        text("update transfers set status='received', received_at=now() where id=:id"),
        {"id": transfer_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="transfer.received",
        entity="transfer",
        entity_id=transfer_id,
        after={str(k): v for k, v in got.items()},
    )
    return await transfer_payload(ctx.db, transfer_id)


@router.post("/transfers/{transfer_id}/cancel")
async def cancel_transfer(transfer_id: uuid.UUID, body: CancelIn, ctx: Editor) -> dict[str, Any]:
    """M11.12: before it is received. If it was sent, the goods go back to the sender."""
    t = await _transfer(ctx.db, transfer_id, lock=True)
    reason = body.reason.strip()
    if not reason:
        raise AppError("CANCEL_REASON_REQUIRED", status_code=422)
    if t.status not in ("requested", "sent"):
        raise AppError("TRANSFER_CLOSED", status_code=409)
    if t.status == "sent":
        lines = await ctx.db.execute(
            text("select product_id, qty_milli from transfer_lines where transfer_id=:t"),
            {"t": transfer_id},
        )
        for line in lines.all():
            # Back into the very batches they left.
            for batch, part, _, _ in await _sent_parts(ctx, t, line.product_id):
                await _move(ctx, t.from_branch_id, line.product_id, part, transfer_id, batch)
    await ctx.db.execute(
        text(
            "update transfers set status='cancelled', cancel_reason=:r, cancelled_at=now(), "
            "cancelled_by=:u where id=:id"
        ),
        {"r": reason, "u": ctx.principal.user_id, "id": transfer_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="transfer.cancelled",
        entity="transfer",
        entity_id=transfer_id,
        after={"reason": reason, "was": t.status},
    )
    return await transfer_payload(ctx.db, transfer_id)
