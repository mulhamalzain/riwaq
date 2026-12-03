"""Stock screen (M11.1, PRD 13.5 «المخزون»). Every movement is a ledger row: a receipt from a
supplier, a manual adjustment with its reason, or a sale. The balance is their sum. Each product
may carry its own low-stock level (otherwise the shop-wide default). A sale may take the balance
below zero: the shop sells what is on the shelf, and the screen shows it."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.router import _get_product, resolve_branch
from app.reports.service import LOW_STOCK_MILLI

router = APIRouter(prefix="/api/v1", tags=["stock"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]

MAX_QTY = 100_000_000  # 100,000 units in thousandths
REASON = {"receive": "purchase", "adjust": "adjust"}


class MoveIn(BaseModel):
    product_id: uuid.UUID
    kind: Literal["receive", "adjust"]
    qty_milli: int = Field(ge=-MAX_QTY, le=MAX_QTY)
    reason: str | None = Field(default=None, max_length=200)
    branch_id: uuid.UUID | None = None


class LevelIn(BaseModel):
    low_stock_milli: int | None = Field(default=None, ge=0, le=MAX_QTY)


@router.get("/stock")
async def stock_list(ctx: Viewer, branch_id: uuid.UUID | None = None) -> dict[str, Any]:
    branch = await resolve_branch(ctx, branch_id)
    rows = await ctx.db.execute(
        text(
            "select p.id, p.name, p.kind = 'weighed' as by_weight, p.low_stock_milli, "
            "coalesce(sum(l.qty_milli), 0) as qty, "
            "coalesce(bool_or(l.qty_milli > 0), false) as received from products p "
            "left join stock_ledger l on l.product_id = p.id and l.branch_id = :b "
            "where p.deleted_at is null and p.track_stock and p.kind <> 'service' "
            "group by p.id order by p.name"
        ),
        {"b": branch},
    )
    items = []
    for r in rows:
        qty = int(r.qty)
        level = LOW_STOCK_MILLI if r.low_stock_milli is None else int(r.low_stock_milli)
        items.append(
            {
                "product_id": str(r.id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": qty,
                "low_stock_milli": r.low_stock_milli,
                "level_milli": level,
                # Same rule as the home report: no warning before anything was received.
                "low": bool(r.received) and qty <= level,
                "negative": qty < 0,
            }
        )
    return {"branch_id": str(branch), "default_level_milli": LOW_STOCK_MILLI, "items": items}


@router.post("/stock/moves", status_code=201)
async def stock_move(body: MoveIn, ctx: Editor) -> dict[str, Any]:
    product = await _get_product(ctx.db, body.product_id)  # 404 for another shop (RLS)
    if not product.track_stock or product.kind == "service":
        raise AppError("STOCK_NOT_TRACKED", status_code=422)
    note = (body.reason or "").strip() or None
    if body.kind == "receive" and body.qty_milli <= 0:
        raise AppError("STOCK_QTY_POSITIVE", status_code=422)
    if body.kind == "adjust":
        if body.qty_milli == 0:
            raise AppError("STOCK_QTY_ZERO", status_code=422)
        if note is None:
            raise AppError("STOCK_REASON_REQUIRED", status_code=422)
    if product.kind != "weighed" and body.qty_milli % 1000:
        raise AppError("WHOLE_PIECES", status_code=422)
    branch = await resolve_branch(ctx, body.branch_id)
    move_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, reason, "
            "note, created_by) values (:id, :t, :b, :p, :q, :r, :n, :u)"
        ),
        {
            "id": move_id,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "p": body.product_id,
            "q": body.qty_milli,
            "r": REASON[body.kind],
            "n": note,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action=f"stock.{body.kind}",
        entity="product",
        entity_id=body.product_id,
        after=body.model_dump(mode="json"),
    )
    return {"id": str(move_id)}


@router.patch("/stock/{product_id}")
async def stock_level(product_id: uuid.UUID, body: LevelIn, ctx: Editor) -> dict[str, Any]:
    await _get_product(ctx.db, product_id)
    await ctx.db.execute(
        text("update products set low_stock_milli=:v, updated_at=now() where id=:id"),
        {"v": body.low_stock_milli, "id": product_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="stock.level",
        entity="product",
        entity_id=product_id,
        after=body.model_dump(mode="json"),
    )
    return {"product_id": str(product_id), "low_stock_milli": body.low_stock_milli}
