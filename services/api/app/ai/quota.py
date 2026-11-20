"""Assistant usage limits (PRD 10.3, owner spec 2026-11-20).

- Daily quota per plan, read from the `plans` table (data, not code): edits and questions are
  separate buckets. The day is the Riyadh calendar day, so it resets at Riyadh midnight.
- Consumption is one conditional upsert: two concurrent requests at the last unit cannot both
  pass (the row lock serialises them; the second sees used = limit).
- Rate limit per user: RATE_PER_MINUTE in fixed one-minute windows (Redis in production).
- Every model call is logged (tenant, user, kind, provider, model, duration, success) without
  the user's text."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.core.ratelimit import RateLimiter
from app.reports.service import RIYADH

Bucket = Literal["edit", "question"]
RATE_PER_MINUTE = 6


def utcnow() -> datetime:
    return datetime.now(UTC)


def riyadh_day(now: datetime | None = None) -> date:
    return (now or utcnow()).astimezone(RIYADH).date()


async def limits(db: AsyncSession, tenant_id: uuid.UUID) -> dict[Bucket, int]:
    row = (
        await db.execute(
            text(
                "select p.ai_edits_per_day as e, p.ai_questions_per_day as q from tenants t "
                "join plans p on p.key = t.plan_key where t.id = :t"
            ),
            {"t": tenant_id},
        )
    ).one()
    return {"edit": int(row.e), "question": int(row.q)}


async def used(db: AsyncSession) -> dict[Bucket, int]:
    rows = await db.execute(
        text("select kind, used from ai_usage_daily where day = :d"), {"d": riyadh_day()}
    )
    out: dict[Bucket, int] = {"edit": 0, "question": 0}
    for r in rows:
        out[r.kind] = int(r.used)
    return out


async def consume(db: AsyncSession, tenant_id: uuid.UUID, bucket: Bucket, limit: int) -> bool:
    """Take one unit if any is left today (atomic)."""
    if limit <= 0:
        return False
    row = (
        await db.execute(
            text(
                "insert into ai_usage_daily (tenant_id, day, kind, used) values (:t, :d, :k, 1) "
                "on conflict (tenant_id, day, kind) do update set used = ai_usage_daily.used + 1 "
                "where ai_usage_daily.used < :limit returning used"
            ),
            {"t": tenant_id, "d": riyadh_day(), "k": bucket, "limit": limit},
        )
    ).first()
    return row is not None


async def rate_retry_after(limiter: RateLimiter, user_id: uuid.UUID) -> int | None:
    """None if allowed; otherwise seconds until the current minute window ends."""
    now = utcnow()
    window = int(now.timestamp()) // 60
    if await limiter.hit(f"ai:rate:{user_id}:{window}", RATE_PER_MINUTE, 60):
        return None
    return 60 - now.second


async def log_call(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    user_id: uuid.UUID,
    kind: str,
    provider: str,
    model: str,
    duration_ms: int,
    ok: bool,
) -> None:
    await db.execute(
        text(
            "insert into ai_calls (id, tenant_id, user_id, kind, provider, model, duration_ms, "
            "ok) values (:id, :t, :u, :k, :p, :m, :d, :ok)"
        ),
        {
            "id": uuid7(),
            "t": tenant_id,
            "u": user_id,
            "k": kind,
            "p": provider,
            "m": model,
            "d": duration_ms,
            "ok": ok,
        },  # fmt: skip
    )
