"""Loyalty points (M12.1, PRD 13.6). The owner turns the program on and sets the points a riyal
earns and what a point is worth. A sale for a known customer earns points on the part not paid
with points; «نقاط» pays part of a sale; points may expire after the days the owner chose. The
book is append-only; the balance is computed from it (earliest-expiring points are spent first)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.rewards import customer_cards

router = APIRouter(prefix="/api/v1", tags=["loyalty"])

Viewer = Annotated[TenantContext, Depends(require("customers.view"))]
Owner = Annotated[TenantContext, Depends(require("settings.edit"))]


@dataclass(frozen=True)
class Program:
    enabled: bool = False
    points_per_riyal: int = 1
    point_value: int = 5  # halalas
    expiry_days: int | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "points_per_riyal": self.points_per_riyal,
            "point_value": self.point_value,
            "expiry_days": self.expiry_days,
        }


class ProgramIn(BaseModel):
    enabled: bool
    points_per_riyal: int = Field(default=1, ge=1, le=1000)
    point_value: int = Field(default=5, ge=1, le=10_000)
    expiry_days: int | None = Field(default=None, ge=1, le=3650)


async def get_program(db: AsyncSession) -> Program:
    row = (
        await db.execute(
            text("select enabled, points_per_riyal, point_value, expiry_days from loyalty_programs")
        )
    ).first()
    if row is None:
        return Program()
    return Program(bool(row.enabled), row.points_per_riyal, row.point_value, row.expiry_days)


@router.get("/loyalty")
async def read_program(ctx: Viewer) -> dict[str, Any]:
    cards = (
        await ctx.db.execute(text("select count(*) from stamp_cards where active"))
    ).scalar_one()
    return {**(await get_program(ctx.db)).payload(), "stamp_cards": int(cards)}


@router.put("/loyalty")
async def save_program(body: ProgramIn, ctx: Owner) -> dict[str, Any]:
    await ctx.db.execute(
        text(
            "insert into loyalty_programs (tenant_id, enabled, points_per_riyal, point_value, "
            "expiry_days, updated_by) values (:t, :e, :ppr, :pv, :x, :u) "
            "on conflict (tenant_id) do update set enabled=excluded.enabled, "
            "points_per_riyal=excluded.points_per_riyal, point_value=excluded.point_value, "
            "expiry_days=excluded.expiry_days, updated_by=excluded.updated_by, updated_at=now()"
        ),
        {
            "t": ctx.principal.tenant_id,
            "e": body.enabled,
            "ppr": body.points_per_riyal,
            "pv": body.point_value,
            "x": body.expiry_days,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="loyalty.program",
        entity="loyalty",
        entity_id=None,
        after=body.model_dump(),
    )
    return (await get_program(ctx.db)).payload()


@dataclass
class Balance:
    points: int
    next_expiry: datetime | None


async def balance(db: AsyncSession, customer_id: uuid.UUID) -> Balance:
    """Replays the book: points come in as lots (with their expiry); points going out are taken
    from the lots that expire first and were still valid at that moment. What cannot be covered
    is carried as a debt against later lots (e.g. a refund taking back points already spent)."""
    rows = await db.execute(
        text(
            "select points, expires_at, created_at from loyalty_ledger "
            "where customer_id=:c order by created_at, id"
        ),
        {"c": customer_id},
    )
    lots: list[list[Any]] = []  # [remaining, expires_at]
    debt = 0
    for r in rows:
        if r.points > 0:
            lot = [int(r.points), r.expires_at]
            take = min(debt, lot[0])
            lot[0] -= take
            debt -= take
            lots.append(lot)
            continue
        need = -int(r.points)
        live = sorted(
            (lt for lt in lots if lt[0] > 0 and (lt[1] is None or lt[1] > r.created_at)),
            key=lambda lt: (lt[1] is None, lt[1] or r.created_at),
        )
        for lt in live:
            take = min(need, lt[0])
            lt[0] -= take
            need -= take
            if need == 0:
                break
        debt += need
    now = datetime.now(UTC)
    valid = [lt for lt in lots if lt[0] > 0 and (lt[1] is None or lt[1] > now)]
    expiries = [lt[1] for lt in valid if lt[1] is not None]
    return Balance(sum(lt[0] for lt in valid) - debt, min(expiries) if expiries else None)


@router.get("/data/customers/{customer_id}/loyalty")
async def customer_points(customer_id: uuid.UUID, ctx: Viewer) -> dict[str, Any]:
    found = (
        await ctx.db.execute(
            text("select 1 from customers where id=:c and deleted_at is null"), {"c": customer_id}
        )
    ).first()
    if found is None:  # missing, deleted, or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    program = await get_program(ctx.db)
    bal = await balance(ctx.db, customer_id)
    moves = await ctx.db.execute(
        text(
            "select kind, points, order_id, created_at from loyalty_ledger "
            "where customer_id=:c order by created_at desc, id desc limit 50"
        ),
        {"c": customer_id},
    )
    return {
        "enabled": program.enabled,
        "balance": bal.points,
        "value": max(bal.points, 0) * program.point_value,
        "point_value": program.point_value,
        "next_expiry": None if bal.next_expiry is None else bal.next_expiry.isoformat(),
        "cards": await customer_cards(ctx.db, customer_id),
        "moves": [
            {
                "kind": m.kind,
                "points": int(m.points),
                "order_id": None if m.order_id is None else str(m.order_id),
                "at": m.created_at.isoformat(),
            }
            for m in moves
        ],
    }


async def _add(
    ctx: TenantContext,
    customer_id: uuid.UUID,
    kind: str,
    points: int,
    order_id: uuid.UUID | None,
    expiry_days: int | None = None,
) -> None:
    if points == 0:
        return
    expires = (
        datetime.now(UTC) + timedelta(days=expiry_days)
        if expiry_days and kind in ("earn", "refund")
        else None
    )
    await ctx.db.execute(
        text(
            "insert into loyalty_ledger (id, tenant_id, customer_id, kind, points, order_id, "
            "expires_at, created_by) values (:id, :t, :c, :k, :p, :o, :x, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "c": customer_id,
            "k": kind,
            "p": points,
            "o": order_id,
            "x": expires,
            "u": ctx.principal.user_id,
        },
    )


def points_for(amount: int, program: Program) -> int:
    """Points needed to pay an amount (halalas), rounded up so the shop never gives more."""
    return -(-amount // program.point_value)


async def check_points_payment(
    ctx: TenantContext, customer_id: uuid.UUID | None, amount: int
) -> Program:
    """Called before a sale is written. Locks the customer so two tills cannot spend the same
    points at once."""
    program = await get_program(ctx.db)
    if not program.enabled:
        raise AppError("LOYALTY_OFF", status_code=422)
    if customer_id is None:
        raise AppError("POINTS_CUSTOMER_REQUIRED", status_code=422)
    await ctx.db.execute(text("select 1 from customers where id=:c for update"), {"c": customer_id})
    if (await balance(ctx.db, customer_id)).points < points_for(amount, program):
        raise AppError("POINTS_LOW", status_code=422)
    return program


async def after_sale(
    ctx: TenantContext,
    customer_id: uuid.UUID | None,
    order_id: uuid.UUID,
    gross: int,
    on_points: int,
    on_credit: int = 0,
) -> None:
    if customer_id is None:
        return
    program = await get_program(ctx.db)
    if on_points:
        await _add(ctx, customer_id, "redeem", -points_for(on_points, program), order_id)
    if program.enabled:
        # M12.5b: the «آجل» part earns nothing now; it earns when it is paid.
        earned = (gross - on_points - on_credit) * program.points_per_riyal // 100
        await _add(ctx, customer_id, "earn", earned, order_id, program.expiry_days)


async def after_credit_payment(ctx: TenantContext, customer_id: uuid.UUID, amount: int) -> None:
    """M12.5b: a payment of the credit book earns the points of what was paid (no sale)."""
    program = await get_program(ctx.db)
    if program.enabled:
        earned = amount * program.points_per_riyal // 100
        await _add(ctx, customer_id, "earn", earned, None, program.expiry_days)


async def after_refund(
    ctx: TenantContext,
    customer_id: uuid.UUID | None,
    order_id: uuid.UUID,
    order_gross: int,
    method: str,
    gross: int,
) -> None:
    """Takes back the points the refunded part earned (in proportion, over all refunds of the
    sale), and gives the refund as points when the cashier chose «نقاط»."""
    if customer_id is None:
        return
    sums = (
        await ctx.db.execute(
            text(
                "select coalesce(sum(points) filter (where kind='earn'), 0) as earned, "
                "coalesce(-sum(points) filter (where kind='reverse'), 0) as reversed, "
                "(select coalesce(sum(gross), 0) from refunds where order_id=:o) as refunded "
                "from loyalty_ledger where order_id=:o"
            ),
            {"o": order_id},
        )
    ).one()
    if order_gross > 0 and sums.earned:
        due = int(sums.earned) * min(int(sums.refunded), order_gross) // order_gross
        await _add(ctx, customer_id, "reverse", -(due - int(sums.reversed)), order_id)
    if method == "points":
        program = await get_program(ctx.db)
        await _add(
            ctx, customer_id, "refund", points_for(gross, program), order_id, program.expiry_days
        )
