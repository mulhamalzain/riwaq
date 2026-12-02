"""Appointments (M9.4, PRD 13.8): a booking takes its provider's time from its start for its
duration plus the gap. The `appointments` table mirrors live bookings, and its exclusion
constraint refuses overlaps; this module turns that refusal into an Arabic answer."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.models import Entity
from app.config_engine.validate import live
from app.core.errors import AppError
from app.core.messages import MESSAGES

OVERLAP = "appointments_no_overlap"


def slot_range(start: str, duration: int, gap: int) -> tuple[datetime, datetime]:
    begin = datetime.fromisoformat(start)
    return begin, begin + timedelta(minutes=duration + gap)


def _provider_label(entity: Entity, key: str, value: str) -> str:
    field = next((f for f in live(entity.fields) if f.key == key), None)
    for option in (field.options or []) if field else []:
        if option.value == value:
            return str(option.label)
    return value


async def free_slot(db: AsyncSession, record_id: uuid.UUID) -> None:
    await db.execute(text("delete from appointments where id=:id"), {"id": record_id})


async def hold_slot(
    db: AsyncSession, tenant_id: Any, entity: Entity, record_id: uuid.UUID, data: dict[str, Any]
) -> None:
    """Take (or move) the booking's time. Items without a provider, start or duration hold none."""
    sched = entity.schedule
    if sched is None:
        return
    provider = data.get(sched.provider_field)
    start = data.get(sched.start_field)
    duration = data.get(sched.duration_field)
    if not provider or not start or not isinstance(duration, int | float) or duration <= 0:
        await free_slot(db, record_id)
        return
    begin, end = slot_range(start, int(duration), sched.gap_minutes or 0)
    try:
        async with db.begin_nested():
            await db.execute(
                text(
                    "insert into appointments (id, tenant_id, entity, provider, during) "
                    "values (:id, :t, :e, :p, tstzrange(:a, :b)) "
                    "on conflict (id) do update set provider=excluded.provider, "
                    "during=excluded.during"
                ),
                {
                    "id": record_id,
                    "t": tenant_id,
                    "e": entity.key,
                    "p": provider,
                    "a": begin,
                    "b": end,
                },
            )
    except IntegrityError as exc:
        if OVERLAP not in str(exc.orig):
            raise
        who = _provider_label(entity, sched.provider_field, str(provider))
        raise AppError(
            "SLOT_TAKEN",
            status_code=409,
            extra={"fields": {sched.start_field: MESSAGES["SLOT_TAKEN"].format(provider=who)}},
            provider=who,
        ) from exc
