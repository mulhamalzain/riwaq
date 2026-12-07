"""Suppliers and purchases (M11.6, PRD 13.5). A purchase order lists what is bought from a
supplier and at what unit cost. Goods may arrive in parts: each receipt enters stock (reason
'purchase') and updates the product's cost as a weighted average of what is on the shelf and what
arrived. Payments reduce what is still owed; they are never edited or deleted."""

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
from app.pos.recipes import MAX_QTY, _product
from app.pos.router import resolve_branch

router = APIRouter(prefix="/api/v1", tags=["purchases"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]

MAX_COST = 100_000_000
PLAIN = "select * from purchase_orders where id=:id"
LOCKED = "select * from purchase_orders where id=:id for update"


class SupplierIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    note: str | None = Field(default=None, max_length=300)


class LineIn(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=MAX_QTY)
    unit_cost: int = Field(ge=0, le=MAX_COST)


class OrderIn(BaseModel):
    supplier_id: uuid.UUID
    lines: list[LineIn] = Field(min_length=1, max_length=100)
    branch_id: uuid.UUID | None = None


class ReceiveLine(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=MAX_QTY)


class ReceiveIn(BaseModel):
    lines: list[ReceiveLine] = Field(min_length=1, max_length=100)


class CancelIn(BaseModel):
    reason: str = Field(max_length=200)


class PaymentIn(BaseModel):
    amount: int = Field(gt=0, le=MAX_COST)


# ------------------------------------------------------------------------------ suppliers


@router.get("/suppliers")
async def list_suppliers(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select s.id, s.name, s.phone, s.note, "
            "coalesce((select sum(o.total) from purchase_orders o "
            "  where o.supplier_id = s.id and o.status <> 'cancelled'), 0) "
            "- coalesce((select sum(p.amount) from purchase_payments p "
            "  join purchase_orders o on o.id = p.order_id where o.supplier_id = s.id), 0) "
            "as owed from suppliers s where s.deleted_at is null order by s.name"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "phone": r.phone,
                "note": r.note,
                "owed": int(r.owed),
            }
            for r in rows
        ]
    }


@router.post("/suppliers", status_code=201)
async def create_supplier(body: SupplierIn, ctx: Editor) -> dict[str, Any]:
    supplier_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into suppliers (id, tenant_id, name, phone, note) "
            "values (:id, :t, :n, :p, :note)"
        ),
        {
            "id": supplier_id,
            "t": ctx.principal.tenant_id,
            "n": body.name.strip(),
            "p": (body.phone or "").strip() or None,
            "note": (body.note or "").strip() or None,
        },
    )
    return {"id": str(supplier_id), "name": body.name.strip(), "owed": 0}


async def _supplier(db: AsyncSession, supplier_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text("select id, name from suppliers where id=:id and deleted_at is null"),
            {"id": supplier_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


# ------------------------------------------------------------------------------ orders


async def _order(db: AsyncSession, order_id: uuid.UUID, lock: bool = False) -> Any:
    row = (await db.execute(text(LOCKED if lock else PLAIN), {"id": order_id})).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def order_payload(db: AsyncSession, order_id: uuid.UUID) -> dict[str, Any]:
    o = await _order(db, order_id)
    supplier = await _supplier(db, o.supplier_id)
    rows = await db.execute(
        text(
            "select l.product_id, p.name, p.kind = 'weighed' as by_weight, l.qty_milli, "
            "l.unit_cost, l.received_milli from purchase_lines l "
            "join products p on p.id = l.product_id where l.order_id=:o order by p.name"
        ),
        {"o": order_id},
    )
    paid = (
        await db.execute(
            text("select coalesce(sum(amount), 0) from purchase_payments where order_id=:o"),
            {"o": order_id},
        )
    ).scalar_one()
    return {
        "id": str(o.id),
        "number": int(o.number),
        "status": o.status,
        "cancel_reason": o.cancel_reason,
        "supplier_id": str(o.supplier_id),
        "supplier": supplier.name,
        "created_at": o.created_at.isoformat(),
        "lines": [
            {
                "product_id": str(r.product_id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": int(r.qty_milli),
                "unit_cost": int(r.unit_cost),
                "received_milli": int(r.received_milli),
                "total": round(int(r.qty_milli) * int(r.unit_cost) / 1000),
            }
            for r in rows
        ],
        "total": int(o.total),
        "paid": int(paid),
        "remaining": 0 if o.status == "cancelled" else int(o.total) - int(paid),
    }


@router.get("/purchases")
async def list_orders(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select o.id, o.number, o.status, o.total, o.created_at, s.name as supplier, "
            "case when o.status = 'cancelled' then 0 else o.total - coalesce((select sum(amount) "
            "  from purchase_payments p where p.order_id = o.id), 0) end as remaining "
            "from purchase_orders o join suppliers s on s.id = o.supplier_id "
            "order by o.number desc limit 50"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "number": int(r.number),
                "status": r.status,
                "supplier": r.supplier,
                "total": int(r.total),
                "remaining": int(r.remaining),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/purchases", status_code=201)
async def create_order(body: OrderIn, ctx: Editor) -> dict[str, Any]:
    await _supplier(ctx.db, body.supplier_id)  # 404 for another shop's supplier (RLS)
    branch = await resolve_branch(ctx, body.branch_id)
    seen: set[uuid.UUID] = set()
    total = 0
    for line in body.lines:
        if line.product_id in seen:
            raise AppError("PURCHASE_DUPLICATE", status_code=422)
        seen.add(line.product_id)
        item = await _product(ctx.db, line.product_id)
        if item.kind == "service":
            raise AppError("STOCK_NOT_TRACKED", status_code=422)
        if item.kind != "weighed" and line.qty_milli % 1000:
            raise AppError("WHOLE_PIECES", status_code=422)
        total += round(line.qty_milli * line.unit_cost / 1000)
    await ctx.db.execute(
        text("select pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"{ctx.principal.tenant_id}/purchase"},
    )
    number = int(
        (
            await ctx.db.execute(text("select coalesce(max(number), 0) + 1 from purchase_orders"))
        ).scalar_one()
    )
    order_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into purchase_orders (id, tenant_id, branch_id, supplier_id, number, total, "
            "created_by) values (:id, :t, :b, :s, :n, :total, :u)"
        ),
        {
            "id": order_id,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "s": body.supplier_id,
            "n": number,
            "total": total,
            "u": ctx.principal.user_id,
        },
    )
    for line in body.lines:
        await ctx.db.execute(
            text(
                "insert into purchase_lines (id, tenant_id, order_id, product_id, qty_milli, "
                "unit_cost) values (:id, :t, :o, :p, :q, :c)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "o": order_id,
                "p": line.product_id,
                "q": line.qty_milli,
                "c": line.unit_cost,
            },
        )
    return await order_payload(ctx.db, order_id)


@router.get("/purchases/{order_id}")
async def get_order(order_id: uuid.UUID, ctx: Viewer) -> dict[str, Any]:
    return await order_payload(ctx.db, order_id)


@router.post("/purchases/{order_id}/receive")
async def receive(order_id: uuid.UUID, body: ReceiveIn, ctx: Editor) -> dict[str, Any]:
    o = await _order(ctx.db, order_id, lock=True)
    if o.status in ("received", "cancelled"):
        raise AppError("PURCHASE_CLOSED", status_code=409)
    for got in body.lines:
        line = (
            await ctx.db.execute(
                text(
                    "select l.qty_milli, l.received_milli, l.unit_cost, p.cost, p.kind, "
                    "p.track_stock from purchase_lines l join products p on p.id = l.product_id "
                    "where l.order_id=:o and l.product_id=:p"
                ),
                {"o": order_id, "p": got.product_id},
            )
        ).first()
        if line is None:
            raise AppError("NOT_FOUND", status_code=404)
        if got.qty_milli > int(line.qty_milli) - int(line.received_milli):
            raise AppError("PURCHASE_OVER_RECEIPT", status_code=422)
        if line.kind != "weighed" and got.qty_milli % 1000:
            raise AppError("WHOLE_PIECES", status_code=422)
        # Weighted average: what is on the shelf (never below zero) at its cost, plus what came.
        on_hand = max(
            0,
            int(
                (
                    await ctx.db.execute(
                        text(
                            "select coalesce(sum(qty_milli), 0) from stock_ledger "
                            "where product_id=:p and branch_id=:b"
                        ),
                        {"p": got.product_id, "b": o.branch_id},
                    )
                ).scalar_one()
            ),
        )
        unit = int(line.unit_cost)
        cost = (
            unit
            if line.cost is None or on_hand == 0
            else round(
                (on_hand * int(line.cost) + got.qty_milli * unit) / (on_hand + got.qty_milli)
            )
        )
        await ctx.db.execute(
            text("update products set cost=:c, updated_at=now() where id=:p"),
            {"c": cost, "p": got.product_id},
        )
        await ctx.db.execute(
            text(
                "update purchase_lines set received_milli = received_milli + :q "
                "where order_id=:o and product_id=:p"
            ),
            {"q": got.qty_milli, "o": order_id, "p": got.product_id},
        )
        if line.track_stock:
            await ctx.db.execute(
                text(
                    "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, "
                    "reason, ref_id, unit_cost, created_by) "
                    "values (:id, :t, :b, :p, :q, 'purchase', :r, :c, :u)"
                ),
                {
                    "id": uuid7(),
                    "t": ctx.principal.tenant_id,
                    "b": o.branch_id,
                    "p": got.product_id,
                    "q": got.qty_milli,
                    "r": order_id,
                    "c": unit,
                    "u": ctx.principal.user_id,
                },
            )
    left = (
        await ctx.db.execute(
            text(
                "select count(*) from purchase_lines "
                "where order_id=:o and received_milli < qty_milli"
            ),
            {"o": order_id},
        )
    ).scalar_one()
    await ctx.db.execute(
        text("update purchase_orders set status=:s where id=:id"),
        {"s": "partial" if left else "received", "id": order_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="purchase.received",
        entity="purchase_order",
        entity_id=order_id,
        after=body.model_dump(mode="json"),
    )
    return await order_payload(ctx.db, order_id)


@router.post("/purchases/{order_id}/payments")
async def pay(order_id: uuid.UUID, body: PaymentIn, ctx: Editor) -> dict[str, Any]:
    o = await _order(ctx.db, order_id, lock=True)
    if o.status == "cancelled":
        raise AppError("PURCHASE_CLOSED", status_code=409)
    current = await order_payload(ctx.db, order_id)
    if body.amount > current["remaining"]:
        raise AppError("PURCHASE_OVERPAID", status_code=422)
    await ctx.db.execute(
        text(
            "insert into purchase_payments (id, tenant_id, order_id, amount, created_by) "
            "values (:id, :t, :o, :a, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "o": order_id,
            "a": body.amount,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="purchase.paid",
        entity="purchase_order",
        entity_id=order_id,
        after={"amount": body.amount},
    )
    return await order_payload(ctx.db, order_id)


@router.post("/purchases/{order_id}/cancel")
async def cancel_order(order_id: uuid.UUID, body: CancelIn, ctx: Editor) -> dict[str, Any]:
    """M11.12: only before anything was received or paid; it then stops counting as owed."""
    o = await _order(ctx.db, order_id, lock=True)
    reason = body.reason.strip()
    if not reason:
        raise AppError("CANCEL_REASON_REQUIRED", status_code=422)
    if o.status == "cancelled":
        raise AppError("PURCHASE_CLOSED", status_code=409)
    if o.status != "open":
        raise AppError("PURCHASE_RECEIVED_CANNOT_CANCEL", status_code=409)
    paid = (
        await ctx.db.execute(
            text("select count(*) from purchase_payments where order_id=:o"), {"o": order_id}
        )
    ).scalar_one()
    if paid:
        raise AppError("PURCHASE_PAID_CANNOT_CANCEL", status_code=409)
    await ctx.db.execute(
        text(
            "update purchase_orders set status='cancelled', cancel_reason=:r, "
            "cancelled_at=now(), cancelled_by=:u where id=:id"
        ),
        {"r": reason, "u": ctx.principal.user_id, "id": order_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="purchase.cancelled",
        entity="purchase_order",
        entity_id=order_id,
        after={"reason": reason},
    )
    return await order_payload(ctx.db, order_id)
