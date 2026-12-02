"""Board actions (M9.2, PRD 18.2 path 2): when an item on a stage board moves into the board's
ready stage, the customer gets one Arabic message from a server template. The model never writes
it, and a failing provider never blocks the move (the attempt is logged and retried next time)."""

from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.sms import SmsSender
from app.config_engine.models import Entity, TenantConfig
from app.config_engine.validate import live
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES, VALIDATION_MESSAGES

log = logging.getLogger("riwaq.board")
Outcome = Literal["sent", "failed"] | None

TEMPLATES = {"car": "SMS_READY_CAR", "order": "SMS_READY_ORDER"}


def _phone(entity: Entity, data: dict[str, Any]) -> str | None:
    for f in live(entity.fields):
        if f.type == "phone" and data.get(f.key):
            return str(data[f.key])
    return None


async def tell_customer_if_ready(
    db: AsyncSession,
    sms: SmsSender,
    *,
    tenant_id: uuid.UUID,
    config: TenantConfig,
    entity: Entity,
    record_id: uuid.UUID,
    before: dict[str, Any],
    after: dict[str, Any],
) -> Outcome:
    boards = [
        v
        for v in live(config.views)
        if v.entity == entity.key and v.type == "kanban" and v.ready_stage and v.ready_message
    ]
    for board in boards:
        stage = board.stage_field or ""
        if after.get(stage) != board.ready_stage or before.get(stage) == board.ready_stage:
            continue
        phone = _phone(entity, after)
        if phone is None:
            return None
        already = (
            await db.execute(
                text(
                    "select 1 from message_log where record_id=:r and event='ready' "
                    "and status='sent'"
                ),
                {"r": record_id},
            )
        ).first()
        if already:
            return None
        shop = (
            await db.execute(text("select name from tenants where id=:t"), {"t": tenant_id})
        ).scalar_one()
        title = str(after.get(entity.title_field or "", "")) if entity.title_field else ""
        message = MESSAGES[TEMPLATES[str(board.ready_message)]].format(shop=shop, title=title)
        status: Literal["sent", "failed"] = "sent"
        try:
            await sms.send(phone, message)
        except Exception:  # the provider is outside our control; the move must still succeed
            log.exception("ready message failed for record %s", record_id)
            status = "failed"
        await db.execute(
            text(
                "insert into message_log (id, tenant_id, record_id, event, status, phone_last4) "
                "values (:id, :t, :r, 'ready', :s, :p)"
            ),
            {"id": uuid7(), "t": tenant_id, "r": record_id, "s": status, "p": phone[-4:]},
        )
        return status
    return None


# ------------------------------------------------------------- deposit and remaining (M9.3)


def _amount(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0


def apply_payment_fields(entity: Entity, data: dict[str, Any]) -> dict[str, Any]:
    """«المتبقي» = المبلغ − العربون, always computed here; whatever the client sent is ignored."""
    plan = entity.payment
    if plan is None:
        return data
    total, deposit = _amount(data, plan.total_field), _amount(data, plan.deposit_field)
    if deposit > total:
        raise AppError(
            "VALIDATION_ERROR",
            status_code=422,
            extra={"fields": {plan.deposit_field: VALIDATION_MESSAGES["deposit_over_total"]}},
        )
    return {**data, plan.remaining_field: total - deposit}


def payment_state(entity: Entity, data: dict[str, Any], paid_amount: int) -> dict[str, Any]:
    plan = entity.payment
    if plan is None:
        return {"paid": paid_amount > 0}
    total = _amount(data, plan.total_field)
    return {
        "paid": total > 0 and paid_amount >= total,
        "paid_amount": paid_amount,
        "balance": max(total - paid_amount, 0),
    }


def part_amount(entity: Entity, data: dict[str, Any], part: str, paid_amount: int) -> int | None:
    """Amount the cashier collects for «العربون» or «المتبقي»; None = nothing left to collect."""
    plan = entity.payment
    assert plan is not None
    total, deposit = _amount(data, plan.total_field), _amount(data, plan.deposit_field)
    if part == "deposit":
        return deposit if deposit > 0 and paid_amount == 0 else None
    left = total - paid_amount
    return left if left > 0 else None
