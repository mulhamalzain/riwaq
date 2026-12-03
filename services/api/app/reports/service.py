"""Read-only report functions (PRD 10.2 step 7, 13.10). The sales report API and the
assistant call the same functions, so the assistant can only repeat server numbers.
Periods are computed in Asia/Riyadh and stored/compared in UTC; the week starts on Sunday."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.messages import REPORT_PERIODS

RIYADH = ZoneInfo("Asia/Riyadh")
Period = Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month"]
PERIODS: tuple[Period, ...] = (
    "today", "yesterday", "this_week", "last_week", "this_month", "last_month",
)  # fmt: skip
LOW_STOCK_MILLI = 5000  # 5 units


def _d(day: datetime) -> str:
    return day.strftime("%d/%m/%Y")


def riyadh_today(now: datetime | None = None) -> date:
    """Today's date in Riyadh (dates the owner types, such as expiry, are Riyadh dates)."""
    return (now or datetime.now(UTC)).astimezone(RIYADH).date()


def period_bounds(period: str, now: datetime | None = None) -> tuple[datetime, datetime, str]:
    """[start, end) in UTC and an Arabic label with Riyadh dates."""
    local = (now or datetime.now(UTC)).astimezone(RIYADH)
    today = local.replace(hour=0, minute=0, second=0, microsecond=0)
    week = today - timedelta(days=(today.weekday() + 1) % 7)  # Sunday
    month = today.replace(day=1)
    prev_month = (month - timedelta(days=1)).replace(day=1)
    spans = {
        "today": (today, today + timedelta(days=1)),
        "yesterday": (today - timedelta(days=1), today),
        "this_week": (week, week + timedelta(days=7)),
        "last_week": (week - timedelta(days=7), week),
        "this_month": (month, (month + timedelta(days=32)).replace(day=1)),
        "last_month": (prev_month, month),
    }
    if period not in spans:
        raise ValueError(period)
    start, end = spans[period]
    last = end - timedelta(days=1)
    dates = _d(start) if last == start else f"{_d(start)} - {_d(last)}"
    label = f"{REPORT_PERIODS[period]} ({dates})"
    return start.astimezone(UTC), end.astimezone(UTC), label


# Branch filter in every query: :all = no branch restriction (RLS limits rows to the tenant
# either way); otherwise only :branches.


def _params(branches: Sequence[uuid.UUID], **extra: Any) -> dict[str, Any]:
    return {"all": not branches, "branches": list(branches), **extra}


async def sales_summary(
    db: AsyncSession, start: datetime, end: datetime, branches: Sequence[uuid.UUID] = ()
) -> dict[str, int]:
    params = _params(branches, s=start, e=end)
    orders = (
        await db.execute(
            text(
                "select count(*) as n, coalesce(sum(gross), 0) as gross from orders "
                "where not training and created_at >= :s and created_at < :e "
                "and (:all or branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    refunds = (
        await db.execute(
            text(
                "select coalesce(sum(r.gross), 0) as gross from refunds r join orders o "
                "on o.id = r.order_id where not o.training and r.created_at >= :s "
                "and r.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    gross, refunded = int(orders.gross), int(refunds.gross)
    return {
        "orders_count": int(orders.n),
        "gross": gross,
        "refunds": refunded,
        "net_sales": gross - refunded,
    }


async def top_products(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
    limit: int = 5,
) -> list[dict[str, Any]]:
    rows = await db.execute(
        text(
            "select i.name, sum(i.qty_milli - i.refunded_qty_milli) as qty, sum(i.gross) as gross "
            "from order_items i join orders o on o.id = i.order_id "
            "where not o.training and o.created_at >= :s and o.created_at < :e "
            "and (:all or o.branch_id = any(cast(:branches as uuid[]))) "
            "group by i.name order by qty desc, gross desc limit :n"
        ),
        _params(branches, s=start, e=end, n=limit),
    )
    return [{"name": r.name, "qty_milli": int(r.qty), "gross": int(r.gross)} for r in rows]


async def low_stock(
    db: AsyncSession, branches: Sequence[uuid.UUID] = (), threshold_milli: int = LOW_STOCK_MILLI
) -> list[dict[str, Any]]:
    rows = await db.execute(
        text(
            "select p.name, coalesce(sum(l.qty_milli), 0) as qty from products p "
            "left join stock_ledger l on l.product_id = p.id "
            "and (:all or l.branch_id = any(cast(:branches as uuid[]))) "
            "where p.deleted_at is null and p.track_stock "
            "and exists (select 1 from stock_ledger r "
            "  where r.product_id = p.id and r.qty_milli > 0) "
            "group by p.id, p.name "
            "having coalesce(sum(l.qty_milli), 0) <= coalesce(p.low_stock_milli, :t) "
            "order by qty, p.name limit 20"
        ),
        _params(branches, t=threshold_milli),
    )
    return [{"name": r.name, "qty_milli": int(r.qty)} for r in rows]


async def compare_periods(
    db: AsyncSession, first: str, second: str, branches: Sequence[uuid.UUID] = ()
) -> dict[str, Any]:
    a_start, a_end, a_label = period_bounds(first)
    b_start, b_end, b_label = period_bounds(second)
    a = await sales_summary(db, a_start, a_end, branches)
    b = await sales_summary(db, b_start, b_end, branches)
    return {
        "first": {**a, "label": a_label},
        "second": {**b, "label": b_label},
        "difference": a["net_sales"] - b["net_sales"],
    }
