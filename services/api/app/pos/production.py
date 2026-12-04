"""Production orders (M11.5, PRD 13.5 «أوامر الإنتاج»). A batch of a product whose recipe is
«يُحضَّر دفعات» takes the ingredients out of stock and puts the made quantity in, in one
transaction, and keeps the batch's cost (ingredients at their current cost)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.recipes import MAX_QTY, _product
from app.pos.router import resolve_branch

router = APIRouter(prefix="/api/v1", tags=["production"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]


class ProductionIn(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=MAX_QTY)
    branch_id: uuid.UUID | None = None


async def _ledger(
    ctx: TenantContext,
    branch: uuid.UUID,
    product: uuid.UUID,
    qty: int,
    ref: uuid.UUID,
    cost: int | None,
) -> None:
    await ctx.db.execute(
        text(
            "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, reason, "
            "ref_id, unit_cost, created_by) "
            "values (:id, :t, :b, :p, :q, 'production', :r, :c, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "b": branch,
            "p": product,
            "q": qty,
            "r": ref,
            "c": cost,
            "u": ctx.principal.user_id,
        },
    )


@router.post("/production", status_code=201)
async def produce(body: ProductionIn, ctx: Editor) -> dict[str, Any]:
    item = await _product(ctx.db, body.product_id)  # 404 for another shop (RLS)
    if not item.made_in_batches:
        raise AppError("PRODUCTION_NOT_BATCH", status_code=422)
    if item.kind != "weighed" and body.qty_milli % 1000:
        raise AppError("WHOLE_PIECES", status_code=422)
    branch = await resolve_branch(ctx, body.branch_id)
    lines = (
        await ctx.db.execute(
            text(
                "select r.ingredient_id, r.stock_milli, p.cost, "
                "p.track_stock and p.kind <> 'service' as tracked "
                "from recipe_lines r join products p on p.id = r.ingredient_id "
                "where r.product_id=:p"
            ),
            {"p": body.product_id},
        )
    ).all()
    await ctx.db.execute(
        text("select pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"{ctx.principal.tenant_id}/production"},
    )
    number = int(
        (
            await ctx.db.execute(text("select coalesce(max(number), 0) + 1 from production_orders"))
        ).scalar_one()
    )
    order_id = uuid7()
    total: int | None = 0
    for line in lines:
        used = round(int(line.stock_milli) * body.qty_milli / 1000)
        if line.cost is None:
            total = None
        elif total is not None:
            total += round(used * int(line.cost) / 1000)
        if line.tracked and used:
            await _ledger(ctx, branch, line.ingredient_id, -used, order_id, line.cost)
    await ctx.db.execute(
        text(
            "insert into production_orders (id, tenant_id, branch_id, number, product_id, "
            "qty_milli, cost, created_by) values (:id, :t, :b, :n, :p, :q, :c, :u)"
        ),
        {
            "id": order_id,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "n": number,
            "p": body.product_id,
            "q": body.qty_milli,
            "c": total,
            "u": ctx.principal.user_id,
        },
    )
    if item.track_stock:
        unit = None if total is None else round(total * 1000 / body.qty_milli)
        await _ledger(ctx, branch, body.product_id, body.qty_milli, order_id, unit)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="production.made",
        entity="product",
        entity_id=body.product_id,
        after={"number": number, "qty_milli": body.qty_milli, "cost": total},
    )
    return {
        "id": str(order_id),
        "number": number,
        "product_id": str(body.product_id),
        "name": item.name,
        "qty_milli": body.qty_milli,
        "cost": total,
    }


@router.get("/production")
async def list_production(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select o.id, o.number, o.qty_milli, o.cost, o.created_at, p.name, "
            "p.kind = 'weighed' as by_weight from production_orders o "
            "join products p on p.id = o.product_id order by o.number desc limit 50"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "number": int(r.number),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": int(r.qty_milli),
                "cost": r.cost,
                "at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
