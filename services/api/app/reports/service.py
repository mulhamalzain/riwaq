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


PAYMENT_LABELS: dict[str, str] = {
    "cash": "نقدي",
    "card": "بطاقة",
    "transfer": "تحويل",
    "credit": "آجل",
    "points": "نقاط",
    "gift_card": "بطاقة هدية",
    "split": "مقسّم",
}

EXPENSE_CATEGORY_LABELS: dict[str, str] = {
    "rent": "إيجار",
    "salaries": "رواتب",
    "utilities": "كهرباء ومياه",
    "materials": "مواد وخامات",
    "maintenance": "صيانة",
    "marketing": "تسويق",
    "other": "أخرى",
}


def resolve_bounds(
    period: str, from_date: date | None = None, to_date: date | None = None
) -> tuple[datetime, datetime, date, date, str, bool]:
    """Returns (start_utc, end_utc, start_riyadh_date, end_riyadh_date, label, is_hourly)."""
    if from_date is not None and to_date is not None:
        if to_date < from_date:
            from_date, to_date = to_date, from_date
        start_local = datetime(from_date.year, from_date.month, from_date.day, tzinfo=RIYADH)
        end_local = datetime(to_date.year, to_date.month, to_date.day, tzinfo=RIYADH) + timedelta(
            days=1
        )
        label = (
            start_local.strftime("%d/%m/%Y")
            if from_date == to_date
            else f"{start_local.strftime('%d/%m/%Y')} - {to_date.strftime('%d/%m/%Y')}"
        )
        return (
            start_local.astimezone(UTC),
            end_local.astimezone(UTC),
            from_date,
            to_date,
            label,
            from_date == to_date,
        )
    start_utc, end_utc, label = period_bounds(period)
    s_date = start_utc.astimezone(RIYADH).date()
    e_date = (end_utc.astimezone(RIYADH) - timedelta(days=1)).date()
    return start_utc, end_utc, s_date, e_date, label, period in ("today", "yesterday")


async def sales_breakdown(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
    hourly: bool = False,
) -> dict[str, Any]:
    params = _params(branches, s=start, e=end)
    totals = (
        await db.execute(
            text(
                "select count(*) as n, coalesce(sum(net), 0) as net, "
                "coalesce(sum(vat), 0) as vat, coalesce(sum(gross), 0) as gross "
                "from orders where not training and created_at >= :s and created_at < :e "
                "and (:all or branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    refunds = (
        await db.execute(
            text(
                "select coalesce(sum(r.net), 0) as net, coalesce(sum(r.vat), 0) as vat, "
                "coalesce(sum(r.gross), 0) as gross "
                "from refunds r join orders o on o.id = r.order_id "
                "where not o.training and r.created_at >= :s and r.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    discounts_row = (
        await db.execute(
            text(
                "select coalesce(sum(i.discount), 0) as disc "
                "from order_items i join orders o on o.id = i.order_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()

    orders_count = int(totals.n)
    gross = int(totals.gross)
    vat = int(totals.vat)
    net_ex_vat = int(totals.net)
    refunds_gross = int(refunds.gross)
    net_sales = gross - refunds_gross
    avg_invoice = round(gross / orders_count) if orders_count else 0

    trunc = "hour" if hourly else "day"
    fmt = "%H:00" if hourly else "%Y-%m-%d"
    series_rows = (
        await db.execute(
            text(
                "select date_trunc(:trunc, created_at at time zone 'Asia/Riyadh') as bucket, "
                "count(*) as n, coalesce(sum(gross), 0) as gross "
                "from orders where not training and created_at >= :s and created_at < :e "
                "and (:all or branch_id = any(cast(:branches as uuid[]))) "
                "group by bucket order by bucket"
            ),
            {**params, "trunc": trunc},
        )
    ).all()
    series = [
        {
            "bucket": r.bucket.strftime(fmt),
            "orders_count": int(r.n),
            "gross_halalas": int(r.gross),
        }
        for r in series_rows
    ]

    branch_rows = (
        await db.execute(
            text(
                "select o.branch_id, coalesce(b.name, 'الفرع الرئيسي') as name, "
                "count(*) as n, coalesce(sum(o.gross), 0) as gross "
                "from orders o left join branches b on b.id = o.branch_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[]))) "
                "group by o.branch_id, b.name order by gross desc"
            ),
            params,
        )
    ).all()
    by_branch = [
        {
            "branch_id": str(r.branch_id),
            "name": r.name,
            "orders_count": int(r.n),
            "amount_halalas": int(r.gross),
        }
        for r in branch_rows
    ]

    pay_rows = (
        await db.execute(
            text(
                "select p.method, coalesce(sum(p.amount), 0) as amount "
                "from payments p join orders o on o.id = p.order_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[]))) "
                "group by p.method order by amount desc"
            ),
            params,
        )
    ).all()
    by_payment_method = [
        {
            "method": r.method,
            "label": PAYMENT_LABELS.get(r.method, r.method),
            "amount_halalas": int(r.amount),
        }
        for r in pay_rows
    ]

    by_channel = (
        [
            {
                "channel": "pos",
                "label": "نقطة البيع",
                "orders_count": orders_count,
                "amount_halalas": gross,
            }
        ]
        if gross or orders_count
        else []
    )

    cat_rows = (
        await db.execute(
            text(
                "select coalesce(c.name, 'غير مصنف') as name, "
                "coalesce(sum(i.qty_milli - i.refunded_qty_milli), 0) as qty, "
                "coalesce(sum(i.gross), 0) as gross "
                "from order_items i join orders o on o.id = i.order_id "
                "left join products p on p.id = i.product_id "
                "left join categories c on c.id = p.category_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[]))) "
                "group by c.name order by gross desc"
            ),
            params,
        )
    ).all()
    by_category = [
        {"name": r.name, "qty_milli": int(r.qty), "amount_halalas": int(r.gross)} for r in cat_rows
    ]

    staff_rows = (
        await db.execute(
            text(
                "select coalesce(u.display_name, u.phone, 'موظف') as name, "
                "count(*) as n, coalesce(sum(o.gross), 0) as gross "
                "from orders o left join users u on u.id = o.created_by "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[]))) "
                "group by u.display_name, u.phone order by gross desc"
            ),
            params,
        )
    ).all()
    by_staff = [
        {"name": r.name, "orders_count": int(r.n), "amount_halalas": int(r.gross)}
        for r in staff_rows
    ]

    top = await top_products(db, start, end, branches, limit=10)
    return {
        "orders_count": orders_count,
        "gross_halalas": gross,
        "vat_halalas": vat,
        "net_ex_vat_halalas": net_ex_vat,
        "refunds_halalas": refunds_gross,
        "net_sales_halalas": net_sales,
        "avg_invoice_halalas": avg_invoice,
        "discounts_halalas": int(discounts_row.disc),
        "series": series,
        "by_branch": by_branch,
        "by_payment_method": by_payment_method,
        "by_channel": by_channel,
        "by_category": by_category,
        "top_products": top,
        "by_staff": by_staff,
    }


async def vat_report(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    start_date: date,
    end_date: date,
    branches: Sequence[uuid.UUID] = (),
) -> dict[str, int]:
    params = _params(branches, s=start, e=end, sd=start_date, ed=end_date)
    sales_tax = (
        await db.execute(
            text(
                "select "
                "coalesce(sum(case when i.tax_bp > 0 then i.net else 0 end), 0) as std_net, "
                "coalesce(sum(case when i.tax_bp > 0 then i.vat else 0 end), 0) as std_vat, "
                "coalesce(sum(case when i.tax_bp = 0 then i.net else 0 end), 0) as zero_net "
                "from order_items i join orders o on o.id = i.order_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    refunds = (
        await db.execute(
            text(
                "select coalesce(sum(r.net), 0) as net, coalesce(sum(r.vat), 0) as vat "
                "from refunds r join orders o on o.id = r.order_id "
                "where not o.training and r.created_at >= :s and r.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    exp_vat = (
        await db.execute(
            text(
                "select coalesce(sum(vat_halalas), 0) as vat from expenses "
                "where deleted_at is null and expense_date >= :sd and expense_date <= :ed "
                "and (:all or branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()

    std_net = int(sales_tax.std_net)
    std_vat = int(sales_tax.std_vat)
    zero_net = int(sales_tax.zero_net)
    ref_net = int(refunds.net)
    ref_vat = int(refunds.vat)
    net_output_vat = std_vat - ref_vat
    input_vat = int(exp_vat.vat)
    return {
        "standard_sales_net_halalas": std_net,
        "standard_sales_vat_halalas": std_vat,
        "zero_sales_net_halalas": zero_net,
        "refunds_net_halalas": ref_net,
        "refunds_vat_halalas": ref_vat,
        "net_output_vat_halalas": net_output_vat,
        "input_vat_halalas": input_vat,
        "net_vat_due_halalas": net_output_vat - input_vat,
    }


async def pnl_report(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    start_date: date,
    end_date: date,
    branches: Sequence[uuid.UUID] = (),
) -> dict[str, Any]:
    params = _params(branches, s=start, e=end, sd=start_date, ed=end_date)
    orders = (
        await db.execute(
            text(
                "select coalesce(sum(net), 0) as net from orders "
                "where not training and created_at >= :s and created_at < :e "
                "and (:all or branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    refunds = (
        await db.execute(
            text(
                "select coalesce(sum(r.net), 0) as net "
                "from refunds r join orders o on o.id = r.order_id "
                "where not o.training and r.created_at >= :s and r.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    exp_rows = (
        await db.execute(
            text(
                "select category, coalesce(sum(amount_halalas), 0) as total "
                "from expenses "
                "where deleted_at is null and expense_date >= :sd and expense_date <= :ed "
                "and (:all or branch_id = any(cast(:branches as uuid[]))) "
                "group by category order by total desc"
            ),
            params,
        )
    ).all()

    net_sales_ex_vat = int(orders.net) - int(refunds.net)
    # Estimated COGS from stock_ledger purchase unit_cost averages when recorded, else 0.
    cogs_row = (
        await db.execute(
            text(
                "select coalesce(sum( "
                "  ((i.qty_milli - i.refunded_qty_milli) / 1000.0) * coalesce( "
                "    (select avg(sl.unit_cost) from stock_ledger sl "
                "     where sl.product_id = i.product_id and sl.unit_cost is not null), 0"
                "  )"
                "), 0)::bigint as cogs "
                "from order_items i join orders o on o.id = i.order_id "
                "where not o.training and o.created_at >= :s and o.created_at < :e "
                "and (:all or o.branch_id = any(cast(:branches as uuid[])))"
            ),
            params,
        )
    ).one()
    estimated_cogs = int(cogs_row.cogs)
    expenses_by_category = [
        {
            "category": r.category,
            "label": EXPENSE_CATEGORY_LABELS.get(r.category, r.category),
            "amount_halalas": int(r.total),
        }
        for r in exp_rows
    ]
    total_expenses = sum(int(e["amount_halalas"]) for e in expenses_by_category)
    estimated_net_profit = net_sales_ex_vat - estimated_cogs - total_expenses
    return {
        "net_sales_ex_vat_halalas": net_sales_ex_vat,
        "estimated_cogs_halalas": estimated_cogs,
        "cogs_label": "تكلفة المبيعات (تقديري)",
        "expenses_by_category": expenses_by_category,
        "total_expenses_halalas": total_expenses,
        "estimated_net_profit_halalas": estimated_net_profit,
        "net_profit_label": "صافي الربح (تقديري)",
    }


async def expenses_for_report(
    db: AsyncSession,
    start_date: date,
    end_date: date,
    branches: Sequence[uuid.UUID] = (),
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            text(
                "select title, category, amount_halalas, vat_halalas, expense_date "
                "from expenses "
                "where deleted_at is null and expense_date >= :sd and expense_date <= :ed "
                "and (:all or branch_id = any(cast(:branches as uuid[]))) "
                "order by expense_date desc, created_at desc"
            ),
            _params(branches, sd=start_date, ed=end_date),
        )
    ).all()
    return [
        {
            "title": r.title,
            "category": EXPENSE_CATEGORY_LABELS.get(r.category, r.category),
            "amount_halalas": int(r.amount_halalas),
            "vat_halalas": int(r.vat_halalas),
            "expense_date": r.expense_date.isoformat(),
        }
        for r in rows
    ]


async def staff_report(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
    commission_bp: int = 0,
) -> dict[str, Any]:
    params = _params(branches, s=start, e=end)
    rows = (
        await db.execute(
            text(
                """
                select
                  o.created_by as user_id,
                  coalesce(u.display_name, u.phone, 'موظف') as name,
                  count(*) as orders_count,
                  coalesce(sum(o.gross), 0) as gross_halalas
                from orders o
                left join users u on u.id = o.created_by
                where not o.training
                  and o.created_at >= :s
                  and o.created_at < :e
                  and (:all or o.branch_id = any(cast(:branches as uuid[])))
                group by o.created_by, u.display_name, u.phone
                order by gross_halalas desc
                """
            ),
            params,
        )
    ).all()

    ref_rows = (
        await db.execute(
            text(
                """
                select o.created_by as user_id, coalesce(sum(r.gross), 0) as refunds
                from refunds r
                join orders o on o.id = r.order_id
                where not o.training
                  and r.created_at >= :s
                  and r.created_at < :e
                  and (:all or o.branch_id = any(cast(:branches as uuid[])))
                group by o.created_by
                """
            ),
            params,
        )
    ).all()
    ref_map = {r.user_id: int(r.refunds) for r in ref_rows}

    items = []
    for r in rows:
        gross = int(r.gross_halalas)
        ref = ref_map.get(r.user_id, 0)
        net_sales = gross - ref
        comm = round(net_sales * commission_bp / 10_000) if commission_bp > 0 else 0
        items.append(
            {
                "user_id": str(r.user_id) if r.user_id else None,
                "name": r.name,
                "orders_count": int(r.orders_count),
                "gross_halalas": gross,
                "refunds_halalas": ref,
                "net_sales_halalas": net_sales,
                "commission_bp": commission_bp,
                "estimated_commission_halalas": comm,
            }
        )
    return {"commission_bp": commission_bp, "items": items}


async def shifts_report(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                select
                  cs.id,
                  coalesce(b.name, 'الفرع الرئيسي') as branch_name,
                  coalesce(u.display_name, u.phone, 'موظف') as opened_by_name,
                  cs.status,
                  cs.opening_float,
                  cs.expected_cash,
                  cs.counted_cash,
                  cs.variance,
                  cs.opened_at,
                  cs.closed_at
                from cash_sessions cs
                left join branches b on b.id = cs.branch_id
                left join users u on u.id = cs.opened_by
                where (cs.opened_at >= :s and cs.opened_at < :e or cs.status = 'open')
                  and (:all or cs.branch_id = any(cast(:branches as uuid[])))
                order by cs.opened_at desc
                limit 100
                """
            ),
            _params(branches, s=start, e=end),
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "branch_name": r.branch_name,
                "opened_by": r.opened_by_name,
                "status": r.status,
                "opening_float_halalas": int(r.opening_float),
                "expected_cash_halalas": int(r.expected_cash)
                if r.expected_cash is not None
                else None,
                "counted_cash_halalas": int(r.counted_cash) if r.counted_cash is not None else None,
                "variance_halalas": int(r.variance) if r.variance is not None else None,
                "opened_at": r.opened_at.isoformat(),
                "closed_at": r.closed_at.isoformat() if r.closed_at else None,
            }
            for r in rows
        ]
    }


async def discounts_refunds_report(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
) -> dict[str, Any]:
    params = _params(branches, s=start, e=end)
    disc_row = (
        await db.execute(
            text(
                """
                select coalesce(sum(i.discount), 0) as item_discounts
                from order_items i
                join orders o on o.id = i.order_id
                where not o.training
                  and o.created_at >= :s
                  and o.created_at < :e
                  and (:all or o.branch_id = any(cast(:branches as uuid[])))
                """
            ),
            params,
        )
    ).one()
    ref_rows = (
        await db.execute(
            text(
                """
                select r.id, r.reason, r.net, r.vat, r.gross, r.created_at
                from refunds r
                join orders o on o.id = r.order_id
                where not o.training
                  and r.created_at >= :s
                  and r.created_at < :e
                  and (:all or o.branch_id = any(cast(:branches as uuid[])))
                order by r.created_at desc
                limit 100
                """
            ),
            params,
        )
    ).all()
    refunds_list = [
        {
            "id": str(r.id),
            "reason": r.reason,
            "net_halalas": int(r.net),
            "vat_halalas": int(r.vat),
            "gross_halalas": int(r.gross),
            "created_at": r.created_at.isoformat(),
        }
        for r in ref_rows
    ]
    return {
        "item_discounts_halalas": int(disc_row.item_discounts),
        "refunds_count": len(refunds_list),
        "refunds_gross_halalas": sum(r["gross_halalas"] for r in refunds_list),
        "refunds": refunds_list,
    }
