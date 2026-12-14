"""Gift cards (M12.3, PRD 13.6). The cashier issues a card the customer pays for: cash goes into
the open shift's drawer. The card has a 12-digit number, a balance and an expiry date. «بطاقة هدية»
pays all or part of a sale; what is left stays on the card. A refund to «بطاقة هدية» puts the
amount back on the card that paid. Balances come from an append-only book."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7

router = APIRouter(prefix="/api/v1", tags=["gift-cards"])

Seller = Annotated[TenantContext, Depends(require("pos.sell"))]
Refunder = Annotated[TenantContext, Depends(require("pos.refund"))]

MAX_AMOUNT = 1_000_000  # 10,000.00 riyals


class IssueIn(BaseModel):
    amount: int = Field(ge=100, le=MAX_AMOUNT)
    paid_method: Literal["cash", "card", "transfer"]
    valid_months: int = Field(default=12, ge=1, le=36)
    customer_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None


class VoidIn(BaseModel):
    reason: str = Field(max_length=300)
    method: Literal["cash", "card", "transfer"]


def _status(balance: int, expires_at: datetime, voided: bool = False) -> str:
    if voided:
        return "void"
    if expires_at <= datetime.now(UTC):
        return "expired"
    return "active" if balance > 0 else "empty"


async def _payload(db: AsyncSession, card: Any) -> dict[str, Any]:
    book = (
        await db.execute(
            text(
                "select coalesce(sum(amount), 0) as balance, bool_or(kind='void') as voided "
                "from gift_card_ledger where card_id=:c"
            ),
            {"c": card.id},
        )
    ).one()
    balance = int(book.balance)
    return {
        "id": str(card.id),
        "code": card.code,
        "amount": card.amount,
        "balance": balance,
        "paid_method": card.paid_method,
        "expires_at": card.expires_at.isoformat(),
        "status": _status(balance, card.expires_at, bool(book.voided)),
        "created_at": card.created_at.isoformat(),
    }


async def _new_code(db: AsyncSession) -> str:
    while True:
        code = f"{secrets.randbelow(10**12):012d}"
        taken = (
            await db.execute(text("select 1 from gift_cards where code=:c"), {"c": code})
        ).first()
        if taken is None:
            return code


async def _ledger(
    ctx: TenantContext,
    card_id: uuid.UUID,
    kind: str,
    amount: int,
    order_id: uuid.UUID | None,
    reason: str | None = None,
) -> None:
    await ctx.db.execute(
        text(
            "insert into gift_card_ledger (id, tenant_id, card_id, kind, amount, order_id, "
            "reason, created_by) values (:id, :t, :c, :k, :a, :o, :r, :u)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "c": card_id,
            "k": kind,
            "a": amount,
            "o": order_id,
            "r": reason,
            "u": ctx.principal.user_id,
        },
    )


@router.post("/gift-cards", status_code=201)
async def issue(body: IssueIn, ctx: Seller) -> dict[str, Any]:
    from app.pos.router import open_session, resolve_branch  # the till's own helpers

    branch = await resolve_branch(ctx, body.branch_id)
    session = await open_session(ctx.db, branch)
    if session is None:  # the card is sold at the till, like any sale
        raise AppError("SHIFT_REQUIRED", status_code=409)
    if body.customer_id is not None:
        found = (
            await ctx.db.execute(
                text("select 1 from customers where id=:c and deleted_at is null"),
                {"c": body.customer_id},
            )
        ).first()
        if found is None:
            raise AppError("NOT_FOUND", status_code=404)
    card_id = uuid7()
    code = await _new_code(ctx.db)
    await ctx.db.execute(
        text(
            "insert into gift_cards (id, tenant_id, code, amount, paid_method, session_id, "
            "customer_id, expires_at, created_by) values (:id, :t, :code, :a, :m, :s, :c, :x, :u)"
        ),
        {
            "id": card_id,
            "t": ctx.principal.tenant_id,
            "code": code,
            "a": body.amount,
            "m": body.paid_method,
            "s": session.id,
            "c": body.customer_id,
            "x": datetime.now(UTC) + timedelta(days=30 * body.valid_months),
            "u": ctx.principal.user_id,
        },
    )
    await _ledger(ctx, card_id, "issue", body.amount, None)
    if body.paid_method == "cash":
        await ctx.db.execute(
            text(
                "insert into cash_movements (id, tenant_id, session_id, kind, amount, reason, "
                "created_by) values (:id, :t, :s, 'in', :a, :r, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "s": session.id,
                "a": body.amount,
                "r": f"gift_card:{card_id}",
                "u": ctx.principal.user_id,
            },
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="gift_card.issue",
        entity="gift_card",
        entity_id=card_id,
        after={"amount": body.amount, "paid_method": body.paid_method},
    )
    card = (
        await ctx.db.execute(text("select * from gift_cards where id=:id"), {"id": card_id})
    ).one()
    return await _payload(ctx.db, card)


@router.get("/gift-cards")
async def list_cards(ctx: Seller) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text("select * from gift_cards order by created_at desc, id desc limit 100")
    )
    return {"items": [await _payload(ctx.db, r) for r in rows.all()]}


async def _by_code(db: AsyncSession, code: str, lock: bool = False) -> Any:
    card = (
        await db.execute(
            text("select * from gift_cards where code=:c"), {"c": code.replace(" ", "")}
        )
    ).first()
    if card is None:  # unknown, or another shop's (RLS)
        raise AppError("GIFT_CARD_UNKNOWN", status_code=404)
    if lock:  # cards are never updated, so the lock is a transaction lock on the card's id
        await db.execute(
            text("select pg_advisory_xact_lock(hashtextextended(:k, 0))"),
            {"k": f"gift_card:{card.id}"},
        )
    return card


@router.get("/gift-cards/{code}")
async def read_card(code: str, ctx: Seller) -> dict[str, Any]:
    return await _payload(ctx.db, await _by_code(ctx.db, code))


async def check_gift_payments(ctx: TenantContext, payments: list[Any]) -> list[tuple[Any, int]]:
    """Called before a sale is written: locks each card so two tills cannot spend it twice."""
    wanted: dict[str, int] = {}
    for pay in payments:
        if pay.method != "gift_card":
            continue
        if not pay.gift_card_code:
            raise AppError("GIFT_CARD_CODE_REQUIRED", status_code=422)
        code = pay.gift_card_code.replace(" ", "")
        wanted[code] = wanted.get(code, 0) + pay.amount
    out: list[tuple[Any, int]] = []
    for code, amount in wanted.items():
        card = await _by_code(ctx.db, code, lock=True)
        info = await _payload(ctx.db, card)
        if info["status"] == "void":
            raise AppError("GIFT_CARD_VOID", status_code=422)
        if info["status"] == "expired":
            raise AppError("GIFT_CARD_EXPIRED", status_code=422)
        if info["balance"] < amount:
            raise AppError("GIFT_CARD_LOW", status_code=422)
        out.append((card, amount))
    return out


@router.post("/gift-cards/{code}/void")
async def void_card(code: str, body: VoidIn, ctx: Refunder) -> dict[str, Any]:
    """Cancels a card: what is left goes back to the customer (cash leaves the drawer)."""
    from app.pos.router import open_session, resolve_branch  # the till's own helpers

    reason = body.reason.strip()
    if not reason:
        raise AppError("VOID_REASON_REQUIRED", status_code=422)
    card = await _by_code(ctx.db, code, lock=True)
    info = await _payload(ctx.db, card)
    if info["status"] == "void":
        raise AppError("GIFT_CARD_VOIDED", status_code=409)
    left = int(info["balance"])
    if left <= 0:
        raise AppError("GIFT_CARD_NOTHING_LEFT", status_code=422)
    session = None
    if body.method == "cash":
        session = await open_session(ctx.db, await resolve_branch(ctx, None))
        if session is None:
            raise AppError("SHIFT_REQUIRED", status_code=409)
    await _ledger(ctx, card.id, "void", -left, None, reason)
    if session is not None:
        await ctx.db.execute(
            text(
                "insert into cash_movements (id, tenant_id, session_id, kind, amount, reason, "
                "created_by) values (:id, :t, :s, 'out', :a, :r, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "s": session.id,
                "a": left,
                "r": f"gift_card_void:{card.id}",
                "u": ctx.principal.user_id,
            },
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="gift_card.void",
        entity="gift_card",
        entity_id=card.id,
        after={"returned": left, "method": body.method, "reason": reason},
    )
    return {**await _payload(ctx.db, card), "returned": left}


async def after_sale(ctx: TenantContext, used: list[tuple[Any, int]], order_id: uuid.UUID) -> None:
    for card, amount in used:
        if amount:
            await _ledger(ctx, card.id, "redeem", -amount, order_id)


async def refund_to_card(ctx: TenantContext, order_id: uuid.UUID, gross: int) -> None:
    """A refund «بطاقة هدية» goes back on the card that paid the sale."""
    paid = (
        await ctx.db.execute(
            text(
                "select card_id from gift_card_ledger where order_id=:o and kind='redeem' "
                "order by created_at, id limit 1"
            ),
            {"o": order_id},
        )
    ).first()
    if paid is None:
        raise AppError("GIFT_CARD_NOT_USED", status_code=422)
    voided = (
        await ctx.db.execute(
            text("select 1 from gift_card_ledger where card_id=:c and kind='void'"),
            {"c": paid.card_id},
        )
    ).first()
    if voided is not None:
        raise AppError("GIFT_CARD_VOID", status_code=422)
    await _ledger(ctx, paid.card_id, "refund", gross, order_id)
