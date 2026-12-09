"""Recipes (M11.4, PRD 13.5 «الوصفات»). A dish lists its ingredients (other products) with an
amount and a unit. Selling the dish takes the ingredients out of stock instead of the dish, a
refund puts them back, and the dish's cost is the sum of its ingredients' costs."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7

MAX_QTY = 100_000_000  # same limit as the stock screen

router = APIRouter(prefix="/api/v1", tags=["recipes"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("catalog.edit"))]

Unit = Literal["g", "kg", "ml", "l", "piece"]
# Stock thousandths per one unit: weighed goods count grams (or millilitres), others pieces.
FACTOR: dict[str, int] = {"g": 1, "kg": 1000, "ml": 1, "l": 1000, "piece": 1000}
WEIGHED_UNITS = {"g", "kg", "ml", "l"}


class LineIn(BaseModel):
    ingredient_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=MAX_QTY)  # thousandths of the unit: 150 g = 150000
    unit: Unit


class RecipeIn(BaseModel):
    lines: list[LineIn] = Field(max_length=50)
    # M11.5: made ahead in batches: ingredients leave at production, the sale takes the product.
    batch: bool = False


def to_stock_milli(qty_milli: int, unit: str) -> int:
    return round(qty_milli * FACTOR[unit] / 1000)


async def _product(db: AsyncSession, product_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text(
                "select id, name, kind, price, made_in_batches, track_stock from products "
                "where id=:id and deleted_at is null"
            ),
            {"id": product_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def recipe_payload(db: AsyncSession, product_id: uuid.UUID) -> dict[str, Any]:
    dish = await _product(db, product_id)
    rows = await db.execute(
        text(
            "select r.ingredient_id, p.name, r.qty_milli, r.unit, r.stock_milli, p.cost "
            "from recipe_lines r join products p on p.id = r.ingredient_id "
            "where r.product_id=:p order by r.sort, p.name"
        ),
        {"p": product_id},
    )
    lines = []
    total = 0
    missing = 0
    for r in rows:
        cost = None if r.cost is None else round(int(r.stock_milli) * int(r.cost) / 1000)
        if cost is None:
            missing += 1
        else:
            total += cost
        lines.append(
            {
                "ingredient_id": str(r.ingredient_id),
                "name": r.name,
                "qty_milli": int(r.qty_milli),
                "unit": r.unit,
                "cost": cost,
            }
        )
    return {
        "product_id": str(dish.id),
        "name": dish.name,
        "price": int(dish.price),
        "batch": bool(dish.made_in_batches),
        "lines": lines,
        "cost": total,
        "without_cost": missing,
    }


@router.get("/recipes")
async def list_recipes(ctx: Viewer) -> dict[str, Any]:
    """Every product that can have a recipe, with its computed cost (null when it has none)."""
    rows = await ctx.db.execute(
        text(
            "select p.id, p.name, p.price, p.made_in_batches, count(r.id) as lines, "
            "sum(round(r.stock_milli * i.cost / 1000.0)) as cost "
            "from products p left join recipe_lines r on r.product_id = p.id "
            "left join products i on i.id = r.ingredient_id "
            "where p.deleted_at is null and p.kind <> 'service' "
            "group by p.id order by p.sort, p.name"
        )
    )
    return {
        "items": [
            {
                "product_id": str(r.id),
                "name": r.name,
                "price": int(r.price),
                "lines": int(r.lines),
                "batch": bool(r.made_in_batches),
                "cost": None if r.cost is None else int(r.cost),
            }
            for r in rows
        ]
    }


@router.get("/recipes/{product_id}")
async def get_recipe(product_id: uuid.UUID, ctx: Viewer) -> dict[str, Any]:
    return await recipe_payload(ctx.db, product_id)


@router.put("/recipes/{product_id}")
async def put_recipe(product_id: uuid.UUID, body: RecipeIn, ctx: Editor) -> dict[str, Any]:
    dish = await _product(ctx.db, product_id)
    if dish.kind == "service":
        raise AppError("RECIPE_SERVICE", status_code=422)
    seen: set[uuid.UUID] = set()
    rows = []
    for i, line in enumerate(body.lines):
        if line.ingredient_id == product_id or line.ingredient_id in seen:
            raise AppError("RECIPE_BAD_INGREDIENT", status_code=422)
        seen.add(line.ingredient_id)
        ing = await _product(ctx.db, line.ingredient_id)
        if ing.kind == "service":
            raise AppError("RECIPE_BAD_INGREDIENT", status_code=422)
        weighed = ing.kind == "weighed"
        if (line.unit in WEIGHED_UNITS) != weighed:
            raise AppError("RECIPE_BAD_UNIT", status_code=422, name=ing.name)
        stock = to_stock_milli(line.qty_milli, line.unit)
        if stock < 1:
            raise AppError("RECIPE_TOO_SMALL", status_code=422)
        rows.append((line, stock, i))
    await ctx.db.execute(text("delete from recipe_lines where product_id=:p"), {"p": product_id})
    await ctx.db.execute(
        text("update products set made_in_batches=:b, updated_at=now() where id=:p"),
        {"b": body.batch and bool(rows), "p": product_id},
    )
    for line, stock, i in rows:
        await ctx.db.execute(
            text(
                "insert into recipe_lines (id, tenant_id, product_id, ingredient_id, qty_milli, "
                "unit, stock_milli, sort) values (:id, :t, :p, :ing, :q, :u, :s, :o)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "p": product_id,
                "ing": line.ingredient_id,
                "q": line.qty_milli,
                "u": line.unit,
                "s": stock,
                "o": i,
            },
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="recipe.saved",
        entity="product",
        entity_id=product_id,
        after=body.model_dump(mode="json"),
    )
    return await recipe_payload(ctx.db, product_id)


async def move_stock(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    qty_milli: int,
    reason: Literal["sale", "refund"],
    ref_id: uuid.UUID,
    tracked: bool,
    order_id: uuid.UUID | None = None,
) -> None:
    """Stock effect of selling (negative qty) or refunding (positive) a product: a dish with a
    recipe moves its tracked ingredients; anything else moves itself when tracked."""
    batch = (
        await db.execute(
            text("select made_in_batches from products where id=:p"), {"p": product_id}
        )
    ).scalar()
    lines = (
        []
        if batch
        else (
            await db.execute(
                text(
                    "select r.ingredient_id, r.stock_milli from recipe_lines r "
                    "join products p on p.id = r.ingredient_id "
                    "where r.product_id=:p and p.track_stock and p.kind <> 'service'"
                ),
                {"p": product_id},
            )
        ).all()
    )
    has_recipe = not batch and (
        lines
        or (
            await db.execute(
                text("select exists (select 1 from recipe_lines where product_id=:p)"),
                {"p": product_id},
            )
        ).scalar_one()
    )
    moves = (
        [(r.ingredient_id, round(int(r.stock_milli) * qty_milli / 1000)) for r in lines]
        if has_recipe
        else ([(product_id, qty_milli)] if tracked else [])
    )
    for pid, qty in moves:
        if qty == 0:
            continue
        parts = (
            await sold_batches(db, order_id, pid, qty)
            if reason == "refund" and order_id is not None
            else await fefo(db, branch_id, pid, qty)
        )
        for batch, part in parts:
            await db.execute(
                text(
                    "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, "
                    "reason, ref_id, batch_id, created_by) "
                    "values (:id, :t, :b, :p, :q, :r, :ref, :batch, :u)"
                ),
                {
                    "id": uuid7(),
                    "t": tenant_id,
                    "b": branch_id,
                    "p": pid,
                    "q": part,
                    "r": reason,
                    "ref": ref_id,
                    "batch": batch,
                    "u": user_id,
                },
            )


async def fefo(
    db: AsyncSession,
    branch_id: uuid.UUID,
    product_id: uuid.UUID,
    qty: int,
    *,
    waste: bool = False,
) -> list[tuple[uuid.UUID | None, int]]:
    """M11.9: a quantity going out is taken from the batches that expire first (never from an
    expired one); what the batches cannot cover leaves without a batch. Incoming: no batch.
    Waste (2026-12-09) also clears expired batches, first: expired goods can only be thrown away."""
    if qty >= 0:
        return [(None, qty)]
    batches = await db.execute(
        text(
            "select b.id, coalesce(sum(l.qty_milli), 0) as left_milli from stock_batches b "
            "left join stock_ledger l on l.batch_id = b.id "
            "where b.product_id = :p and b.branch_id = :br "
            "and (:waste or b.expires_on >= (now() at time zone 'Asia/Riyadh')::date) "
            "group by b.id, b.expires_on, b.created_at "
            "having coalesce(sum(l.qty_milli), 0) > 0 order by b.expires_on, b.created_at"
        ),
        {"p": product_id, "br": branch_id, "waste": waste},
    )
    need = -qty
    parts: list[tuple[uuid.UUID | None, int]] = []
    for b in batches:
        if need == 0:
            break
        take = min(need, int(b.left_milli))
        parts.append((b.id, -take))
        need -= take
    if need:
        parts.append((None, -need))
    return parts


async def sold_batches(
    db: AsyncSession, order_id: uuid.UUID, product_id: uuid.UUID, qty: int
) -> list[tuple[uuid.UUID | None, int]]:
    """2026-12-09: a refund puts the goods back into the batches the sale took them from, the
    latest-expiring first (the reverse of the sale), minus what earlier refunds already returned.
    Anything the sale took without a batch comes back without one."""
    rows = await db.execute(
        text(
            "select l.batch_id, -sum(l.qty_milli) - coalesce(("
            "  select sum(r.qty_milli) from stock_ledger r where r.batch_id = l.batch_id "
            "  and r.reason = 'refund' and r.product_id = :p "
            "  and r.ref_id in (select id from refunds where order_id = :o)), 0) as open_milli "
            "from stock_ledger l join stock_batches b on b.id = l.batch_id "
            "where l.ref_id = :o and l.product_id = :p and l.reason = 'sale' "
            "group by l.batch_id, b.expires_on, b.created_at "
            "order by b.expires_on desc, b.created_at desc"
        ),
        {"o": order_id, "p": product_id},
    )
    need = qty
    parts: list[tuple[uuid.UUID | None, int]] = []
    for r in rows:
        if need <= 0:
            break
        take = min(need, int(r.open_milli))
        if take > 0:
            parts.append((r.batch_id, take))
            need -= take
    if need > 0:
        parts.append((None, need))
    return parts
