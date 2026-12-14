"""Automatic promotions (M12.a, PRD 13.2 «العروض التلقائية»، 13.6). The owner makes a promotion:
a percent, or an amount per piece, off one product, one category or everything, with optional
first/last day and optional daily hours («ساعات سعيدة», may cross midnight). The till applies the
running promotion to each line by itself and names it on the sale item; the server checks it fits
that product at that moment and computes the discount from the promotion's own terms, as a line
discount (so the invoice, VAT and refunds stay exact). An offline sale is judged at the time it
happened, even if the promotion was stopped since: it was already paid for at the counter."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, can, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES
from app.pos.money import Line, compute_line, round_half_up

router = APIRouter(prefix="/api/v1", tags=["promotions"])

Owner = Annotated[TenantContext, Depends(require("settings.edit"))]
Seller = Annotated[TenantContext, Depends(require("pos.sell"))]
RIYADH = ZoneInfo("Asia/Riyadh")


class PromotionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["percent", "amount"]
    value: int = Field(ge=1, le=100_000_000)
    product_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    start_time: time | None = None
    end_time: time | None = None

    @model_validator(mode="after")
    def _valid(self) -> PromotionIn:
        if not self.name.strip():
            raise ValueError("name")
        if self.kind == "percent" and self.value > 100:
            raise ValueError("percent")
        if self.kind == "amount" and self.value < 100:
            raise ValueError("amount")
        if self.product_id is not None and self.category_id is not None:
            raise ValueError("target")
        if self.starts_on and self.ends_on and self.starts_on > self.ends_on:
            raise ValueError("days")
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("hours")
        if self.start_time is not None and self.start_time == self.end_time:
            raise ValueError("hours")
        return self


class ActiveIn(BaseModel):
    active: bool


def _hhmm(t: time | None) -> str | None:
    return None if t is None else t.strftime("%H:%M")


def terms(p: Any) -> dict[str, Any]:
    """What the till needs to apply a promotion by itself."""
    return {
        "id": str(p.id),
        "name": p.name,
        "kind": p.kind,
        "value": p.value,
        "product_id": None if p.product_id is None else str(p.product_id),
        "category_id": None if p.category_id is None else str(p.category_id),
        "starts_on": None if p.starts_on is None else p.starts_on.isoformat(),
        "ends_on": None if p.ends_on is None else p.ends_on.isoformat(),
        "start_time": _hhmm(p.start_time),
        "end_time": _hhmm(p.end_time),
    }


async def _target(db: AsyncSession, p: Any) -> str:
    if p.product_id is not None:
        table, ref = "products", p.product_id
    elif p.category_id is not None:
        table, ref = "categories", p.category_id
    else:
        return MESSAGES["PROMO_ALL"]
    name = (await db.execute(text(f"select name from {table} where id=:i"), {"i": ref})).scalar()  # noqa: S608 (fixed table names)
    return str(name or "")


async def _payload(db: AsyncSession, p: Any) -> dict[str, Any]:
    uses = (
        await db.execute(
            text("select count(distinct order_id) from promotion_uses where promotion_id=:p"),
            {"p": p.id},
        )
    ).scalar_one()
    stopped = None if p.stopped_at is None else p.stopped_at.isoformat()
    return {
        **terms(p), "target": await _target(db, p), "uses": int(uses), "active": p.active,
        "stopped_at": stopped,
    }  # fmt: skip


@router.get("/promotions")
async def list_promotions(ctx: Owner) -> dict[str, Any]:
    rows = (await ctx.db.execute(text("select * from promotions order by created_at desc"))).all()
    return {"items": [await _payload(ctx.db, r) for r in rows]}


@router.get("/promotions/live")
async def live_promotions(ctx: Seller) -> dict[str, Any]:
    """The active promotions with their terms; the till checks days and hours itself."""
    rows = (
        await ctx.db.execute(text("select * from promotions where active order by created_at desc"))
    ).all()
    return {"items": [terms(r) for r in rows]}


async def _check_target(db: AsyncSession, body: PromotionIn) -> None:
    for table, ref in (("products", body.product_id), ("categories", body.category_id)):
        if ref is None:
            continue
        found = (
            await db.execute(
                text(f"select 1 from {table} where id=:i and deleted_at is null"),  # noqa: S608
                {"i": ref},
            )
        ).first()
        if found is None:  # missing, deleted, or another shop's (RLS)
            raise AppError("NOT_FOUND", status_code=404)


async def create(ctx: TenantContext, body: PromotionIn) -> Any:
    """Shared by the owner's screen and the assistant's «تطبيق»."""
    await _check_target(ctx.db, body)
    pid = uuid7()
    await ctx.db.execute(
        text(
            "insert into promotions (id, tenant_id, name, kind, value, product_id, category_id, "
            "starts_on, ends_on, start_time, end_time, created_by) values (:id, :t, :n, :k, :v, "
            ":p, :c, :so, :eo, :st, :et, :by)"
        ),
        {
            "id": pid,
            "t": ctx.principal.tenant_id,
            "n": body.name.strip(),
            "k": body.kind,
            "v": body.value,
            "p": body.product_id,
            "c": body.category_id,
            "so": body.starts_on,
            "eo": body.ends_on,
            "st": body.start_time,
            "et": body.end_time,
            "by": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="promotion.create",
        entity="promotion",
        entity_id=pid,
        after=body.model_dump(mode="json"),
    )
    return (await ctx.db.execute(text("select * from promotions where id=:id"), {"id": pid})).one()


@router.post("/promotions", status_code=201)
async def make_promotion(body: PromotionIn, ctx: Owner) -> dict[str, Any]:
    return await _payload(ctx.db, await create(ctx, body))


@router.patch("/promotions/{promotion_id}")
async def set_active(promotion_id: uuid.UUID, body: ActiveIn, ctx: Owner) -> dict[str, Any]:
    row = (
        await ctx.db.execute(
            text(
                "update promotions set active=:a, "
                "stopped_at = case when :a then null else coalesce(stopped_at, now()) end "
                "where id=:id returning *"
            ),
            {"a": body.active, "id": promotion_id},
        )
    ).first()
    if row is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    # M12.9: every stop and restart is kept, so an offline sale is judged at its own time.
    await ctx.db.execute(
        text(
            "insert into promotion_switches (id, tenant_id, promotion_id, active, created_by) "
            "values (:id, :t, :p, :a, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "p": promotion_id,
            "a": body.active,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="promotion.active",
        entity="promotion",
        entity_id=promotion_id,
        after={"active": body.active},
    )
    return await _payload(ctx.db, row)


async def _on_at(db: AsyncSession, p: Any, at: datetime) -> bool:
    """M12.9: was the promotion switched on at that moment? (It starts on when created; the
    last stop or restart at or before that moment decides.)"""
    if p.created_at > at + timedelta(minutes=2):  # a device clock a little ahead is tolerated
        return False
    last = (
        await db.execute(
            text(
                "select active from promotion_switches where promotion_id=:p and created_at <= :at "
                "order by created_at desc limit 1"
            ),
            {"p": p.id, "at": at},
        )
    ).first()
    if last is not None:
        return bool(last.active)
    # No stop or restart in the book before that moment. If it is stopped now and the book has
    # no stop at all, it was stopped before the book existed (0030): the time is unknown, so it
    # counts as stopped since it was made.
    if not p.active and p.stopped_at is None:
        return False
    return True


def running(p: Any, at: datetime) -> bool:
    """Inside its days and daily hours at that moment (Riyadh time)."""
    local = at.astimezone(RIYADH)
    day = local.date()
    if (p.starts_on is not None and day < p.starts_on) or (
        p.ends_on is not None and day > p.ends_on
    ):
        return False
    if p.start_time is None:
        return True
    now = local.time().replace(tzinfo=None)
    if p.start_time < p.end_time:
        return bool(p.start_time <= now < p.end_time)
    return bool(now >= p.start_time or now < p.end_time)  # crosses midnight


def fits(p: Any, product: Any) -> bool:
    if p.product_id is not None:
        return bool(p.product_id == product.id)
    if p.category_id is not None:
        return bool(p.category_id == product.category_id)
    return True


def line_off(p: Any, line: dict[str, Any]) -> int:
    """The extra line discount (in the price's terms) on what is left of the line."""
    base = round_half_up(line["unit_price"] * line["qty_milli"], 1000) - line["discount"]
    if p.kind == "percent":
        return round_half_up(base * p.value, 100)
    return int(min(round_half_up(p.value * line["qty_milli"], 1000), base))


async def apply(
    ctx: TenantContext,
    wanted: list[tuple[uuid.UUID, Any, dict[str, Any]]],
    inclusive: bool,
    occurred: datetime | None,
) -> list[tuple[uuid.UUID, int]]:
    """Discounts the named lines in place. Returns (promotion, discount with VAT) per line."""
    if not wanted:
        return []
    ids = list({pid for pid, _, _ in wanted})
    promos = {
        r.id: r
        for r in await ctx.db.execute(
            text("select * from promotions where id = any(:ids)"), {"ids": ids}
        )
    }
    at = occurred or datetime.now(UTC)
    used: list[tuple[uuid.UUID, int]] = []
    for pid, product, line in wanted:
        p = promos.get(pid)  # another shop's is invisible (RLS)
        ok = (
            p is not None
            and fits(p, product)
            and running(p, at)
            and (p.active if occurred is None else await _on_at(ctx.db, p, at))
        )
        if not ok or p is None:
            raise AppError("PROMOTION_INVALID", status_code=422)
        # M12.12 (owner 2026-12-16): a sale dated back could fall in a past happy hour, and the
        # server cannot tell it from a real offline sale: hours promotions offline need a manager.
        if occurred is not None and p.start_time is not None:
            if not can(ctx.principal, "pos.offline_promotions"):
                raise AppError("PROMOTION_NEEDS_MANAGER", status_code=422)
        extra = line_off(p, line)
        if not extra:
            continue
        before = line["gross"]
        line["discount"] += extra
        amounts = compute_line(
            Line(line["unit_price"], line["qty_milli"], line["tax_bp"], line["discount"]),
            inclusive=inclusive,
        )
        line.update(net=amounts.net, vat=amounts.vat, gross=amounts.gross)
        used.append((pid, before - line["gross"]))
    return used


async def record_uses(
    ctx: TenantContext,
    used: list[tuple[uuid.UUID, int]],
    order_id: uuid.UUID,
    offline: bool = False,
) -> None:
    for pid, discount in used:
        await ctx.db.execute(
            text(
                "insert into promotion_uses (id, tenant_id, promotion_id, order_id, discount, "
                "offline, created_by) values (:id, :t, :p, :o, :d, :off, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "p": pid,
                "o": order_id,
                "d": discount,
                "off": offline,
                "u": ctx.principal.user_id,
            },
        )


@router.get("/promotions/offline-uses")
async def offline_uses(ctx: Owner) -> dict[str, Any]:
    """M12.9: every promotion applied to a sale made offline (the owner checks them)."""
    rows = (
        await ctx.db.execute(
            text(
                "select p.name, u.discount, u.created_at as synced_at, o.created_at as sold_at, "
                "coalesce(nullif(us.display_name, ''), us.phone, '') as cashier "
                "from promotion_uses u join promotions p on p.id = u.promotion_id "
                "join orders o on o.id = u.order_id left join users us on us.id = u.created_by "
                "where u.offline order by o.created_at desc limit 500"
            )
        )
    ).all()
    return {
        "items": [
            {
                "promotion": r.name,
                "discount": r.discount,
                "sold_at": r.sold_at.isoformat(),
                "synced_at": r.synced_at.isoformat(),
                "cashier": r.cashier,
            }
            for r in rows
        ]
    }
