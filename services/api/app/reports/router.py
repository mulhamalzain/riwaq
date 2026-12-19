"""Sales report API (read-only). The assistant uses the same functions (app/reports)."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.models import TenantConfig
from app.config_engine.router import published_config
from app.config_engine.templates import is_service
from app.config_engine.validate import live
from app.core.audit import record as record_audit
from app.core.deps import TenantContext, can, member, require
from app.core.messages import AI_REPORT
from app.pos.router import resolve_branch
from app.reports.export import export_csv, export_pdf
from app.reports.insights import (
    daily_closing_summary,
    product_profitability,
    why_changed,
)
from app.reports.service import (
    compare_periods,
    expenses_for_report,
    low_stock,
    period_bounds,
    pnl_report,
    resolve_bounds,
    riyadh_today,
    sales_breakdown,
    sales_summary,
    top_products,
    vat_report,
)

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
Financial = Annotated[TenantContext, Depends(require("reports.financial"))]
Member = Annotated[TenantContext, Depends(member())]
PeriodParam = Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month"]


@router.get("/sales")
async def sales_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, label = period_bounds(period)
    summary = await sales_summary(ctx.db, start, end, branches)
    return {
        **summary,
        "period": period,
        "label": label,
        "source": AI_REPORT["source_sales"].format(label=label),
    }


def _sar(halalas: int) -> str:
    return f"{halalas / 100:.2f}"


@router.get("/sales/breakdown")
async def sales_breakdown_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, _, _, label, hourly = resolve_bounds(period, from_date, to_date)
    data = await sales_breakdown(ctx.db, start, end, branches, hourly=hourly)
    return {**data, "period": period, "label": label, "hourly": hourly}


@router.get("/vat")
async def vat_return_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, sd, ed, label, _ = resolve_bounds(period, from_date, to_date)
    data = await vat_report(ctx.db, start, end, sd, ed, branches)
    return {**data, "period": period, "label": label}


@router.get("/pnl")
async def pnl_summary_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, sd, ed, label, _ = resolve_bounds(period, from_date, to_date)
    data = await pnl_report(ctx.db, start, end, sd, ed, branches)
    return {**data, "period": period, "label": label}


@router.get("/export")
async def export_report(
    ctx: Financial,
    dataset: Annotated[Literal["sales", "vat", "expenses", "pnl"], Query()],
    format: Annotated[Literal["csv", "pdf"], Query()] = "csv",
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
) -> Response:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, sd, ed, label, hourly = resolve_bounds(period, from_date, to_date)

    title = ""
    headers: list[str] = []
    rows: list[list[str]] = []
    summary_lines: list[str] = []

    if dataset == "sales":
        title = "تقرير المبيعات"
        bd = await sales_breakdown(ctx.db, start, end, branches, hourly=hourly)
        summary_lines = [
            f"صافي المبيعات: {_sar(bd['net_sales_halalas'])} ر.س",
            f"إجمالي المبيعات: {_sar(bd['gross_halalas'])} ر.س",
            f"الضريبة: {_sar(bd['vat_halalas'])} ر.س",
            f"عدد الطلبات: {bd['orders_count']}",
        ]
        headers = ["المنتج", "الكمية", "المبلغ (ر.س)"]
        rows = [
            [
                str(p["name"]),
                f"{int(p['qty_milli']) / 1000:.2f}",
                _sar(int(p["gross"])),
            ]
            for p in bd["top_products"]
        ]
    elif dataset == "vat":
        title = "إقرار ضريبة القيمة المضافة"
        v = await vat_report(ctx.db, start, end, sd, ed, branches)
        headers = ["البند", "المبلغ (ر.س)"]
        rows = [
            ["المبيعات الخاضعة للنسبة الأساسية (صافي)", _sar(v["standard_sales_net_halalas"])],
            ["ضريبة المبيعات الخاضعة (15%)", _sar(v["standard_sales_vat_halalas"])],
            ["المبيعات الصفرية / المعفاة", _sar(v["zero_sales_net_halalas"])],
            ["المرتجعات وإشعارات الدائن (صافي)", _sar(v["refunds_net_halalas"])],
            ["ضريبة المرتجعات", _sar(v["refunds_vat_halalas"])],
            ["صافي ضريبة المخرجات", _sar(v["net_output_vat_halalas"])],
            ["ضريبة المدخلات (المصروفات)", _sar(v["input_vat_halalas"])],
            ["صافي الضريبة المستحقة", _sar(v["net_vat_due_halalas"])],
        ]
    elif dataset == "expenses":
        title = "تقرير المصروفات"
        exp_items = await expenses_for_report(ctx.db, sd, ed, branches)
        headers = ["التاريخ", "الفئة", "الوصف", "المبلغ (ر.س)", "الضريبة (ر.س)"]
        rows = [
            [
                str(e["expense_date"]),
                str(e["category"]),
                str(e["title"]),
                _sar(int(e["amount_halalas"])),
                _sar(int(e["vat_halalas"])),
            ]
            for e in exp_items
        ]
    else:
        title = "الأرباح والخسائر المبسط (تقديري)"
        pnl = await pnl_report(ctx.db, start, end, sd, ed, branches)
        headers = ["البند", "المبلغ (ر.س)"]
        rows = [
            ["صافي المبيعات قبل الضريبة", _sar(pnl["net_sales_ex_vat_halalas"])],
            [pnl["cogs_label"], _sar(pnl["estimated_cogs_halalas"])],
            *[
                [f"مصروف: {c['label']}", _sar(int(c["amount_halalas"]))]
                for c in pnl["expenses_by_category"]
            ],
            ["إجمالي المصروفات", _sar(pnl["total_expenses_halalas"])],
            [pnl["net_profit_label"], _sar(pnl["estimated_net_profit_halalas"])],
        ]

    if format == "csv":
        content = export_csv(headers, rows)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="riwaq-{dataset}.csv"'},
        )

    pdf_bytes = export_pdf(title, label, headers, rows, summary_lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="riwaq-{dataset}.pdf"'},
    )


ComparisonParam = Literal[
    "today_vs_yesterday", "this_week_vs_last_week", "this_month_vs_last_month"
]


@router.get("/why-changed")
async def why_changed_report(
    ctx: Financial,
    request: Request,
    comparison: Annotated[ComparisonParam, Query()] = "today_vs_yesterday",
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    provider = getattr(request.app.state, "ai_provider", None)
    return await why_changed(ctx.db, comparison, branches, provider=provider)


@router.get("/profitability")
async def profitability_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, _, _, label, _ = resolve_bounds(period, from_date, to_date)
    data = await product_profitability(ctx.db, start, end, branches)
    return {**data, "period": period, "period_label": label}


@router.get("/daily-closing")
async def get_daily_closing(
    ctx: Financial,
    request: Request,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    provider = getattr(request.app.state, "ai_provider", None)
    return await daily_closing_summary(ctx.db, branches, provider=provider)


@router.post("/daily-closing/send")
async def send_daily_closing(
    ctx: Financial,
    request: Request,
    branch_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    provider = getattr(request.app.state, "ai_provider", None)
    summary = await daily_closing_summary(ctx.db, branches, provider=provider)
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="daily_closing.sent",
        entity="report",
        after={
            "date": summary["date"],
            "net_sales_halalas": summary["net_sales_halalas"],
            "channel": "log",
        },
    )
    return {"sent": True, "channel": "log", "summary": summary}


HOME_DEFAULT = ["sales_today", "compare_yesterday", "top_products", "low_stock"]
# Money needs reports.financial; product rankings reports.view; stock inventory.view.
HOME_PERMISSION = {
    "sales_today": "reports.financial",
    "compare_yesterday": "reports.financial",
    "top_products": "reports.view",
    "low_stock": "inventory.view",
}


@router.get("/home")
async def home_metrics(ctx: Member) -> dict[str, Any]:
    """M7.7d: the metrics chosen in the designer, in order, limited to what the role may see."""
    config = await published_config(ctx.db)
    home = config.home
    chosen = [str(getattr(m, "value", m)) for m in (home.metrics if home and home.metrics else [])]
    branches = list(ctx.principal.branch_ids)
    out: list[dict[str, Any]] = []
    stock = not is_service(config.business_type)  # services have no stock to run out of
    for key in chosen or [k for k in HOME_DEFAULT if stock or k != "low_stock"]:
        if not can(ctx.principal, HOME_PERMISSION[key]):
            continue
        if key == "sales_today":
            start, end, label = period_bounds("today")
            out.append(
                {"key": key, "label": label, **await sales_summary(ctx.db, start, end, branches)}
            )
        elif key == "compare_yesterday":
            cmp = await compare_periods(ctx.db, "today", "yesterday", branches)
            out.append({"key": key, **cmp})
        elif key == "top_products":
            start, end, _ = period_bounds("today")
            out.append(
                {"key": key, "items": (await top_products(ctx.db, start, end, branches))[:3]}
            )
        else:
            out.append({"key": key, "items": (await low_stock(ctx.db, branches))[:5]})
    alerts = await expiry_alerts(ctx.db, config) if can(ctx.principal, "records.view") else []
    return {"metrics": out, "alerts": alerts}


async def expiry_alerts(db: AsyncSession, config: TenantConfig) -> list[dict[str, Any]]:
    """M9.5b: items past their date or within the entity's days, per entity with `expiry`."""
    views = [v for v in live(config.views) if v.type == "list"]
    out: list[dict[str, Any]] = []
    for entity in live(config.entities):
        if entity.expiry is None or entity.storage != "records":
            continue
        days = entity.expiry.days or 7
        limit = riyadh_today() + timedelta(days=days)
        count = (
            await db.execute(
                text(
                    "select count(*) from records where entity=:e and deleted_at is null "
                    "and coalesce(data->>:f, '') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}' "
                    "and cast(left(data->>:f, 10) as date) <= :limit"
                ),
                {"e": entity.key, "f": entity.expiry.date_field, "limit": limit},
            )
        ).scalar_one()
        if count:
            view = next((v.key for v in views if v.entity == entity.key), None)
            out.append({"entity": entity.key, "view": view, "days": days, "count": int(count)})
    return out
