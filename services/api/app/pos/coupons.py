"""Discount codes (M12.4, PRD 13.6). The owner makes a code: percent or amount off, an optional
minimum order, number of uses and last day. At the till the code discounts the sale: the
discount is spread over the lines as line discounts (in the same terms as the price), so the
invoice, its VAT and any refund stay exact. Each use is written in an append-only book."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.money import Line, compute_line, round_half_up

router = APIRouter(prefix="/api/v1", tags=["coupons"])

Owner = Annotated[TenantContext, Depends(require("settings.edit"))]
Seller = Annotated[TenantContext, Depends(require("pos.sell"))]
RIYADH = ZoneInfo("Asia/Riyadh")
CODE = re.compile(r"^[A-Z0-9]{3,20}$")


def _code(raw: str) -> str:
    return raw.strip().upper()


def _riyals(halalas: int) -> str:
    return f"{halalas // 100}.{halalas % 100:02d} ر.س"


class CouponIn(BaseModel):
    code: str = Field(max_length=20)
    kind: Literal["percent", "amount"]
    value: int = Field(ge=1, le=100_000_000)
    min_order: int = Field(default=0, ge=0, le=100_000_000)
    max_uses: int | None = Field(default=None, ge=1, le=100_000)
    expires_on: date | None = None

    @field_validator("code")
    @classmethod
    def _valid_code(cls, v: str) -> str:
        v = _code(v)
        if not CODE.match(v):
            raise ValueError("code")
        return v

    @model_validator(mode="after")
    def _valid_value(self) -> CouponIn:
        if self.kind == "percent" and self.value > 100:
            raise ValueError("percent")
        if self.kind == "amount" and self.value < 100:
            raise ValueError("amount")
        return self


class ActiveIn(BaseModel):
    active: bool


async def _payload(db: AsyncSession, c: Any) -> dict[str, Any]:
    uses = (
        await db.execute(
            text(
                "select count(*) filter (where kind='use') - count(*) filter (where kind='return') "
                "from coupon_uses where coupon_id=:c"
            ),
            {"c": c.id},
        )
    ).scalar_one()
    last_day = (
        None
        if c.expires_at is None
        else (c.expires_at.astimezone(RIYADH) - timedelta(microseconds=1)).date().isoformat()
    )
    return {
        "id": str(c.id),
        "code": c.code,
        "kind": c.kind,
        "value": c.value,
        "min_order": c.min_order,
        "max_uses": c.max_uses,
        "uses": int(uses),
        "expires_on": last_day,
        "active": c.active,
    }


@router.get("/coupons")
async def list_coupons(ctx: Owner) -> dict[str, Any]:
    rows = (await ctx.db.execute(text("select * from coupons order by created_at desc"))).all()
    return {"items": [await _payload(ctx.db, r) for r in rows]}


@router.post("/coupons", status_code=201)
async def make_coupon(body: CouponIn, ctx: Owner) -> dict[str, Any]:
    taken = (
        await ctx.db.execute(text("select 1 from coupons where code=:c"), {"c": body.code})
    ).first()
    if taken is not None:
        raise AppError("COUPON_TAKEN", status_code=409)
    expires = (
        None
        if body.expires_on is None
        else datetime.combine(body.expires_on + timedelta(days=1), time(), RIYADH).astimezone(UTC)
    )
    cid = uuid7()
    try:
        await ctx.db.execute(
            text(
                "insert into coupons (id, tenant_id, code, kind, value, min_order, max_uses, "
                "expires_at, created_by) values (:id, :t, :code, :k, :v, :m, :u, :x, :by)"
            ),
            {
                "id": cid,
                "t": ctx.principal.tenant_id,
                "code": body.code,
                "k": body.kind,
                "v": body.value,
                "m": body.min_order,
                "u": body.max_uses,
                "x": expires,
                "by": ctx.principal.user_id,
            },
        )
    except IntegrityError as exc:  # two owners typing the same code at once
        raise AppError("COUPON_TAKEN", status_code=409) from exc
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="coupon.create",
        entity="coupon",
        entity_id=cid,
        after=body.model_dump(mode="json"),
    )
    row = (await ctx.db.execute(text("select * from coupons where id=:id"), {"id": cid})).one()
    return await _payload(ctx.db, row)


@router.patch("/coupons/{coupon_id}")
async def set_active(coupon_id: uuid.UUID, body: ActiveIn, ctx: Owner) -> dict[str, Any]:
    row = (
        await ctx.db.execute(
            text("update coupons set active=:a where id=:id returning *"),
            {"a": body.active, "id": coupon_id},
        )
    ).first()
    if row is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="coupon.active",
        entity="coupon",
        entity_id=coupon_id,
        after={"active": body.active},
    )
    return await _payload(ctx.db, row)


async def _usable(db: AsyncSession, raw: str, lock: bool) -> Any:
    c = (
        await db.execute(
            text(
                "select * from coupons where code=:c for update"
                if lock
                else "select * from coupons where code=:c"
            ),
            {"c": _code(raw)},
        )
    ).first()
    if c is None:
        raise AppError("COUPON_UNKNOWN", status_code=404)
    if not c.active:
        raise AppError("COUPON_STOPPED", status_code=422)
    if c.expires_at is not None and c.expires_at <= datetime.now(UTC):
        raise AppError("COUPON_EXPIRED", status_code=422)
    if c.max_uses is not None:
        uses = (
            await db.execute(
                text(
                    "select count(*) filter (where kind='use') "
                    "- count(*) filter (where kind='return') "
                    "from coupon_uses where coupon_id=:c"
                ),
                {"c": c.id},
            )
        ).scalar_one()
        if uses >= c.max_uses:
            raise AppError("COUPON_USED_UP", status_code=422)
    return c


@router.get("/coupons/check")
async def check(code: str, ctx: Seller) -> dict[str, Any]:
    """The till checks a code before payment; it computes the discount with the same rule."""
    c = await _usable(ctx.db, code[:40], lock=False)
    return {"code": c.code, "kind": c.kind, "value": c.value, "min_order": c.min_order}


def _shares(bases: list[int], off: int) -> list[int]:
    total = sum(bases)
    shares = [off * b // total if total else 0 for b in bases]
    left = off - sum(shares)
    for i, b in enumerate(bases):  # the halalas lost to rounding, where there is room
        room = min(left, b - shares[i])
        shares[i] += room
        left -= room
    return shares


async def apply(
    ctx: TenantContext, raw: str, lines: list[dict[str, Any]], inclusive: bool
) -> tuple[uuid.UUID, int]:
    """Discounts the sale's lines in place. Returns the code's id and the discount (gross)."""
    c = await _usable(ctx.db, raw, lock=True)
    before = sum(line["gross"] for line in lines)
    if before < c.min_order:
        raise AppError("COUPON_MIN_ORDER", status_code=422, amount=_riyals(c.min_order))
    bases = [
        round_half_up(line["unit_price"] * line["qty_milli"], 1000) - line["discount"]
        for line in lines
    ]
    if c.kind == "percent":
        shares = [round_half_up(b * c.value, 100) for b in bases]
    else:
        shares = _shares(bases, min(c.value, sum(bases)))
    for line, extra in zip(lines, shares, strict=True):
        if not extra:
            continue
        line["discount"] += extra
        amounts = compute_line(
            Line(line["unit_price"], line["qty_milli"], line["tax_bp"], line["discount"]),
            inclusive=inclusive,
        )
        line.update(net=amounts.net, vat=amounts.vat, gross=amounts.gross)
    return c.id, before - sum(line["gross"] for line in lines)


async def release(ctx: TenantContext, order_id: uuid.UUID) -> None:
    """M12.5: a fully refunded sale gives its code's use back (once)."""
    used = (
        await ctx.db.execute(
            text(
                "select coupon_id, bool_or(kind='return') as returned from coupon_uses "
                "where order_id=:o group by coupon_id"
            ),
            {"o": order_id},
        )
    ).all()
    for u in used:
        if not u.returned:
            await ctx.db.execute(
                text(
                    "insert into coupon_uses (id, tenant_id, coupon_id, order_id, discount, kind, "
                    "created_by) values (:id, :t, :c, :o, 0, 'return', :u)"
                ),
                {
                    "id": uuid7(),
                    "t": ctx.principal.tenant_id,
                    "c": u.coupon_id,
                    "o": order_id,
                    "u": ctx.principal.user_id,
                },
            )


async def record_use(
    ctx: TenantContext, coupon_id: uuid.UUID, order_id: uuid.UUID, discount: int
) -> None:
    await ctx.db.execute(
        text(
            "insert into coupon_uses (id, tenant_id, coupon_id, order_id, discount, created_by) "
            "values (:id, :t, :c, :o, :d, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "c": coupon_id,
            "o": order_id,
            "d": discount,
            "u": ctx.principal.user_id,
        },
    )
