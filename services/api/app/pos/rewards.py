"""Stamp cards (M12.2, PRD 13.6 «أختام (كل 6 أكواب السابع مجانًا)»، path 19). The owner sets a card
on one product or one category: each unit a known customer pays for earns a stamp; a full card
gives the next one free at the till, which uses the stamps. The free unit earns no stamp. The
stamp book is append-only; a card is only stopped, never deleted (its history stays)."""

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
from app.core.messages import MESSAGES
from app.pos.money import Line, compute_line

router = APIRouter(prefix="/api/v1", tags=["loyalty"])

Viewer = Annotated[TenantContext, Depends(require("customers.view"))]
Owner = Annotated[TenantContext, Depends(require("settings.edit"))]


class CardIn(BaseModel):
    product_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    stamps_needed: int = Field(ge=2, le=50)


class CardPatch(BaseModel):
    active: bool | None = None
    stamps_needed: int | None = Field(default=None, ge=2, le=50)


def _card(r: Any) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "name": r.name,
        "product_id": None if r.product_id is None else str(r.product_id),
        "category_id": None if r.category_id is None else str(r.category_id),
        "stamps_needed": int(r.stamps_needed),
        "active": bool(r.active),
    }


async def _get(db: AsyncSession, card_id: uuid.UUID) -> Any:
    row = (
        await db.execute(text("select * from stamp_cards where id=:id"), {"id": card_id})
    ).first()
    if row is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    return row


@router.get("/loyalty/rewards")
async def list_cards(ctx: Viewer) -> dict[str, Any]:
    rows = await ctx.db.execute(text("select * from stamp_cards order by created_at, id"))
    return {"items": [_card(r) for r in rows]}


@router.post("/loyalty/rewards", status_code=201)
async def add_card(body: CardIn, ctx: Owner) -> dict[str, Any]:
    if (body.product_id is None) == (body.category_id is None):
        raise AppError("CARD_TARGET", status_code=422)
    if body.product_id is not None:
        target = (
            await ctx.db.execute(
                text("select name from products where id=:id and deleted_at is null"),
                {"id": body.product_id},
            )
        ).scalar()
    else:
        target = (
            await ctx.db.execute(
                text("select name from categories where id=:id"), {"id": body.category_id}
            )
        ).scalar()
    if target is None:
        raise AppError("NOT_FOUND", status_code=404)
    card_id = await create_card(ctx, body.product_id, body.category_id, target, body.stamps_needed)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="loyalty.card.add",
        entity="stamp_card",
        entity_id=card_id,
        after=body.model_dump(mode="json"),
    )
    return _card(await _get(ctx.db, card_id))


async def create_card(
    ctx: TenantContext,
    product_id: uuid.UUID | None,
    category_id: uuid.UUID | None,
    target: str,
    needed: int,
) -> uuid.UUID:
    """Writes a stamp card (also used by the assistant, M12.b); its name is a server template."""
    card_id = uuid7()
    name = MESSAGES["CARD_NAME"].format(n=needed, target=target)
    await ctx.db.execute(
        text(
            "insert into stamp_cards (id, tenant_id, name, product_id, category_id, "
            "stamps_needed, created_by) values (:id, :t, :n, :p, :c, :s, :u)"
        ),
        {
            "id": card_id,
            "t": ctx.principal.tenant_id,
            "n": name,
            "p": product_id,
            "c": category_id,
            "s": needed,
            "u": ctx.principal.user_id,
        },
    )
    return card_id


@router.patch("/loyalty/rewards/{card_id}")
async def edit_card(card_id: uuid.UUID, body: CardPatch, ctx: Owner) -> dict[str, Any]:
    card = await _get(ctx.db, card_id)
    needed = card.stamps_needed if body.stamps_needed is None else body.stamps_needed
    target = card.name  # the name is rebuilt from the product/category name below
    if body.stamps_needed is not None:
        target = (
            await ctx.db.execute(
                text(
                    "select coalesce((select name from products where id=:p), "
                    "(select name from categories where id=:c))"
                ),
                {"p": card.product_id, "c": card.category_id},
            )
        ).scalar()
        target = MESSAGES["CARD_NAME"].format(n=needed, target=target)
    await ctx.db.execute(
        text(
            "update stamp_cards set active = coalesce(:a, active), stamps_needed = :s, name = :n "
            "where id = :id"
        ),
        {"a": body.active, "s": needed, "n": target, "id": card_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="loyalty.card.edit",
        entity="stamp_card",
        entity_id=card_id,
        after=body.model_dump(exclude_none=True),
    )
    return _card(await _get(ctx.db, card_id))


async def customer_cards(db: AsyncSession, customer_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = await db.execute(
        text(
            "select c.id, c.name, c.stamps_needed, c.product_id, c.category_id, "
            "coalesce(sum(s.stamps), 0) as stamps "
            "from stamp_cards c left join stamp_ledger s on s.card_id = c.id "
            "and s.customer_id = :cu where c.active group by c.id order by c.created_at, c.id"
        ),
        {"cu": customer_id},
    )
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "stamps": int(r.stamps),
            "needed": int(r.stamps_needed),
            "ready": int(r.stamps) >= int(r.stamps_needed),
            "product_id": None if r.product_id is None else str(r.product_id),
            "category_id": None if r.category_id is None else str(r.category_id),
        }
        for r in rows
    ]


async def _qualifies(db: AsyncSession, card: Any, product_ids: list[str]) -> set[str]:
    if not product_ids:
        return set()
    rows = await db.execute(
        text(
            "select id from products where id = any(:ids) "
            "and (id = :p or (category_id is not null and category_id = :c))"
        ),
        {"ids": [uuid.UUID(p) for p in product_ids], "p": card.product_id, "c": card.category_id},
    )
    return {str(r.id) for r in rows}


async def apply_reward(
    ctx: TenantContext,
    customer_id: uuid.UUID | None,
    card_id: uuid.UUID,
    lines: list[dict[str, Any]],
    inclusive: bool,
) -> tuple[Any, int]:
    """Makes one unit of a qualifying line free (the cheapest one). Returns the card and the
    index of that line. Locks the customer so the same full card cannot be used twice."""
    card = await _get(ctx.db, card_id)
    if customer_id is None:
        raise AppError("REWARD_CUSTOMER_REQUIRED", status_code=422)
    if not card.active:
        raise AppError("NOT_FOUND", status_code=404)
    await ctx.db.execute(text("select 1 from customers where id=:c for update"), {"c": customer_id})
    stamps = (
        await ctx.db.execute(
            text(
                "select coalesce(sum(stamps), 0) from stamp_ledger "
                "where card_id=:k and customer_id=:c"
            ),
            {"k": card_id, "c": customer_id},
        )
    ).scalar_one()
    if int(stamps) < int(card.stamps_needed):
        raise AppError("STAMPS_NOT_FULL", status_code=422)
    good = await _qualifies(ctx.db, card, [ln["product_id"] for ln in lines if ln["product_id"]])
    options = [
        i
        for i, ln in enumerate(lines)
        if ln["product_id"] in good and ln["qty_milli"] >= 1000 and ln["discount"] == 0
    ]
    if not options:
        raise AppError("REWARD_ITEM_MISSING", status_code=422)
    i = min(options, key=lambda k: lines[k]["unit_price"])
    ln = lines[i]
    amounts = compute_line(
        Line(ln["unit_price"], ln["qty_milli"], ln["tax_bp"], ln["unit_price"]),
        inclusive=inclusive,
    )
    ln.update(discount=ln["unit_price"], net=amounts.net, vat=amounts.vat, gross=amounts.gross)
    return card, i


async def after_sale_stamps(
    ctx: TenantContext,
    customer_id: uuid.UUID | None,
    order_id: uuid.UUID,
    lines: list[dict[str, Any]],
    redeemed: tuple[Any, int] | None,
) -> None:
    if customer_id is None:
        return
    if redeemed is not None:
        card, _ = redeemed
        await _stamp(ctx, customer_id, card.id, -int(card.stamps_needed), order_id, "redeem")
    cards = (await ctx.db.execute(text("select * from stamp_cards where active"))).all()
    for card in cards:
        good = await _qualifies(
            ctx.db, card, [ln["product_id"] for ln in lines if ln["product_id"]]
        )
        units = sum(ln["qty_milli"] // 1000 for ln in lines if ln["product_id"] in good)
        if redeemed is not None and redeemed[0].id == card.id:
            units -= 1  # the free one earns nothing
        await _stamp(ctx, customer_id, card.id, units, order_id)


async def after_refund_stamps(
    ctx: TenantContext, customer_id: uuid.UUID | None, order_id: uuid.UUID, fully: bool
) -> None:
    """M12.5: takes back the stamps the refunded units earned (a reward's free unit is counted
    as refunded last), and gives a used full card back when the whole sale is refunded."""
    if customer_id is None:
        return
    rows = (
        await ctx.db.execute(
            text(
                "select card_id, "
                "coalesce(sum(stamps) filter (where kind='earn'), 0) as earned, "
                "coalesce(-sum(stamps) filter (where kind='reverse'), 0) as reversed, "
                "coalesce(-sum(stamps) filter (where kind='redeem'), 0) as redeemed, "
                "bool_or(kind='return') as returned "
                "from stamp_ledger where order_id=:o group by card_id"
            ),
            {"o": order_id},
        )
    ).all()
    if not rows:
        return
    items = (
        await ctx.db.execute(
            text(
                "select product_id, qty_milli, refunded_qty_milli from order_items "
                "where order_id=:o and product_id is not null"
            ),
            {"o": order_id},
        )
    ).all()
    for r in rows:
        card = (
            await ctx.db.execute(text("select * from stamp_cards where id=:id"), {"id": r.card_id})
        ).one()
        good = await _qualifies(ctx.db, card, [str(i.product_id) for i in items])
        total = sum(i.qty_milli // 1000 for i in items if str(i.product_id) in good)
        back = sum(i.refunded_qty_milli // 1000 for i in items if str(i.product_id) in good)
        paid = total - (1 if r.redeemed else 0)
        due = min(int(r.earned), min(back, paid))
        await _stamp(ctx, customer_id, r.card_id, -(due - int(r.reversed)), order_id, "reverse")
        if fully and r.redeemed and not r.returned:
            await _stamp(ctx, customer_id, r.card_id, int(r.redeemed), order_id, "return")


async def _stamp(
    ctx: TenantContext,
    customer_id: uuid.UUID,
    card_id: uuid.UUID,
    stamps: int,
    order_id: uuid.UUID,
    kind: str = "earn",
) -> None:
    if stamps == 0:
        return
    await ctx.db.execute(
        text(
            "insert into stamp_ledger (id, tenant_id, customer_id, card_id, stamps, order_id, "
            "kind, created_by) values (:id, :t, :c, :k, :s, :o, :kind, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "c": customer_id,
            "k": card_id,
            "s": stamps,
            "o": order_id,
            "kind": kind,
            "u": ctx.principal.user_id,
        },
    )
