"""Stock count (M11.3, PRD 13.5 «الجرد»). Start a count for every followed product or a chosen few;
it keeps what the system expected at that moment and the cost then. Staff enter what they find,
send it for approval, and someone allowed to approve («اعتماد الجرد») turns the differences into
ledger rows. Sales after the start are already in the ledger, so the difference is taken against
the snapshot, not against the balance at approval."""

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
from app.pos.router import resolve_branch
from app.pos.stock import MAX_QTY

router = APIRouter(prefix="/api/v1", tags=["stock"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]
Approver = Annotated[TenantContext, Depends(require("inventory.approve"))]


PLAIN = "select * from stock_counts where id=:id"
LOCKED = "select * from stock_counts where id=:id for update"


class CountIn(BaseModel):
    """No product_ids: a full count of every product whose stock is followed."""

    product_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    branch_id: uuid.UUID | None = None


class LineIn(BaseModel):
    counted_milli: int = Field(ge=0, le=MAX_QTY)


async def _count(db: AsyncSession, count_id: uuid.UUID, lock: bool = False) -> Any:
    row = (
        await db.execute(
            text(LOCKED if lock else PLAIN),
            {"id": count_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


def _value(diff: int | None, cost: int | None) -> int | None:
    return None if diff is None or cost is None else round(diff * cost / 1000)


async def count_payload(db: AsyncSession, count_id: uuid.UUID) -> dict[str, Any]:
    c = await _count(db, count_id)
    rows = await db.execute(
        text(
            "select l.product_id, p.name, p.kind = 'weighed' as by_weight, l.expected_milli, "
            "l.counted_milli, l.unit_cost from stock_count_lines l "
            "join products p on p.id = l.product_id where l.count_id=:c order by p.name"
        ),
        {"c": count_id},
    )
    lines = []
    total = 0
    counted = 0
    for r in rows:
        diff = None if r.counted_milli is None else int(r.counted_milli) - int(r.expected_milli)
        value = _value(diff, r.unit_cost)
        counted += r.counted_milli is not None
        total += value or 0
        lines.append(
            {
                "product_id": str(r.product_id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "expected_milli": int(r.expected_milli),
                "counted_milli": r.counted_milli,
                "difference_milli": diff,
                "value": value,
            }
        )
    return {
        "id": str(c.id),
        "number": int(c.number),
        "status": c.status,
        "full_count": bool(c.full_count),
        "created_at": c.created_at.isoformat(),
        "lines": lines,
        "counted": counted,
        "total_value": total,
    }


@router.post("/stock/counts", status_code=201)
async def start_count(body: CountIn, ctx: Editor) -> dict[str, Any]:
    branch = await resolve_branch(ctx, body.branch_id)
    await ctx.db.execute(
        text("select pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"{ctx.principal.tenant_id}/stock_count"},
    )
    number = (
        await ctx.db.execute(text("select coalesce(max(number), 0) + 1 from stock_counts"))
    ).scalar_one()
    products = (
        await ctx.db.execute(
            text(
                "select p.id, p.cost, coalesce(sum(l.qty_milli), 0) as qty from products p "
                "left join stock_ledger l on l.product_id = p.id and l.branch_id = :b "
                "where p.deleted_at is null and p.track_stock and p.kind <> 'service' "
                "and (cast(:ids as uuid[]) is null or p.id = any(cast(:ids as uuid[]))) "
                "group by p.id"
            ),
            {
                "b": branch,
                "ids": None if body.product_ids is None else [str(i) for i in body.product_ids],
            },
        )
    ).all()
    if not products:
        raise AppError("COUNT_EMPTY", status_code=422)
    count_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into stock_counts (id, tenant_id, branch_id, number, full_count, created_by) "
            "values (:id, :t, :b, :n, :f, :u)"
        ),
        {
            "id": count_id,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "n": int(number),
            "f": body.product_ids is None,
            "u": ctx.principal.user_id,
        },
    )
    for p in products:
        await ctx.db.execute(
            text(
                "insert into stock_count_lines (id, tenant_id, count_id, product_id, "
                "expected_milli, unit_cost) values (:id, :t, :c, :p, :e, :cost)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "c": count_id,
                "p": p.id,
                "e": int(p.qty),
                "cost": p.cost,
            },
        )
    return await count_payload(ctx.db, count_id)


@router.get("/stock/counts")
async def list_counts(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select id, number, status, full_count, created_at from stock_counts "
            "order by number desc limit 50"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "number": int(r.number),
                "status": r.status,
                "full_count": bool(r.full_count),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/stock/counts/{count_id}")
async def get_count(count_id: uuid.UUID, ctx: Viewer) -> dict[str, Any]:
    return await count_payload(ctx.db, count_id)


@router.put("/stock/counts/{count_id}/lines/{product_id}")
async def set_line(
    count_id: uuid.UUID, product_id: uuid.UUID, body: LineIn, ctx: Editor
) -> dict[str, Any]:
    c = await _count(ctx.db, count_id, lock=True)
    if c.status != "open":
        raise AppError("COUNT_CLOSED", status_code=409)
    line = (
        await ctx.db.execute(
            text(
                "select p.kind from stock_count_lines l join products p on p.id = l.product_id "
                "where l.count_id=:c and l.product_id=:p"
            ),
            {"c": count_id, "p": product_id},
        )
    ).first()
    if line is None:
        raise AppError("NOT_FOUND", status_code=404)
    if line.kind != "weighed" and body.counted_milli % 1000:
        raise AppError("WHOLE_PIECES", status_code=422)
    await ctx.db.execute(
        text("update stock_count_lines set counted_milli=:q where count_id=:c and product_id=:p"),
        {"q": body.counted_milli, "c": count_id, "p": product_id},
    )
    return await count_payload(ctx.db, count_id)


@router.post("/stock/counts/{count_id}/submit")
async def submit_count(count_id: uuid.UUID, ctx: Editor) -> dict[str, Any]:
    c = await _count(ctx.db, count_id, lock=True)
    if c.status != "open":
        raise AppError("COUNT_CLOSED", status_code=409)
    missing = (
        await ctx.db.execute(
            text(
                "select count(*) from stock_count_lines where count_id=:c and counted_milli is null"
            ),
            {"c": count_id},
        )
    ).scalar_one()
    if missing:
        raise AppError("COUNT_UNFINISHED", status_code=422)
    await ctx.db.execute(
        text("update stock_counts set status='submitted', submitted_at=now() where id=:id"),
        {"id": count_id},
    )
    return await count_payload(ctx.db, count_id)


@router.post("/stock/counts/{count_id}/approve")
async def approve_count(count_id: uuid.UUID, ctx: Approver) -> dict[str, Any]:
    c = await _count(ctx.db, count_id, lock=True)
    if c.status == "approved":
        raise AppError("COUNT_APPROVED", status_code=409)
    if c.status == "cancelled":
        raise AppError("COUNT_CLOSED", status_code=409)
    if c.status != "submitted":
        raise AppError("COUNT_NOT_SUBMITTED", status_code=422)
    lines = await ctx.db.execute(
        text(
            "select product_id, counted_milli - expected_milli as diff, unit_cost "
            "from stock_count_lines where count_id=:c and counted_milli <> expected_milli"
        ),
        {"c": count_id},
    )
    for line in lines.all():
        await ctx.db.execute(
            text(
                "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, "
                "reason, ref_id, unit_cost, created_by) "
                "values (:id, :t, :b, :p, :q, 'count', :ref, :cost, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "b": c.branch_id,
                "p": line.product_id,
                "q": int(line.diff),
                "ref": count_id,
                "cost": line.unit_cost,
                "u": ctx.principal.user_id,
            },
        )
    await ctx.db.execute(
        text(
            "update stock_counts set status='approved', approved_by=:u, approved_at=now() "
            "where id=:id"
        ),
        {"u": ctx.principal.user_id, "id": count_id},
    )
    payload = await count_payload(ctx.db, count_id)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="stock.count_approved",
        entity="stock_count",
        entity_id=count_id,
        after={"number": payload["number"], "total_value": payload["total_value"]},
    )
    return payload


@router.post("/stock/counts/{count_id}/cancel")
async def cancel_count(count_id: uuid.UUID, ctx: Editor) -> dict[str, Any]:
    c = await _count(ctx.db, count_id, lock=True)
    if c.status in ("approved", "cancelled"):
        raise AppError("COUNT_CLOSED", status_code=409)
    await ctx.db.execute(
        text("update stock_counts set status='cancelled' where id=:id"), {"id": count_id}
    )
    return await count_payload(ctx.db, count_id)
