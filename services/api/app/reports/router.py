"""Sales report API (read-only). The assistant uses the same functions (app/reports)."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.models import TenantConfig
from app.config_engine.router import published_config
from app.config_engine.templates import is_service
from app.config_engine.validate import live
from app.core.audit import record as record_audit
from app.core.deps import TenantContext, can, member, require
from app.core.errors import AppError
from app.core.ids import uuid7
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
    discounts_refunds_report,
    expenses_for_report,
    low_stock,
    period_bounds,
    pnl_report,
    resolve_bounds,
    riyadh_today,
    sales_breakdown,
    sales_summary,
    shifts_report,
    staff_report,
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


@router.get("/staff")
async def get_staff_report(
    ctx: Financial,
    period: Annotated[PeriodParam, Query()] = "today",
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    branch_id: uuid.UUID | None = None,
    commission_bp: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> dict[str, Any]:
    branches = (
        [await resolve_branch(ctx, branch_id)] if branch_id else list(ctx.principal.branch_ids)
    )
    start, end, _, _, label, _ = resolve_bounds(period, from_date, to_date)
    data = await staff_report(ctx.db, start, end, branches, commission_bp=commission_bp)
    return {**data, "period": period, "label": label}


@router.get("/shifts")
async def get_shifts_report(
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
    data = await shifts_report(ctx.db, start, end, branches)
    return {**data, "period": period, "label": label}


@router.get("/discounts-refunds")
async def get_discounts_refunds_report(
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
    data = await discounts_refunds_report(ctx.db, start, end, branches)
    return {**data, "period": period, "label": label}


class ScheduleCreate(BaseModel):
    dataset: Literal["sales", "vat", "expenses", "pnl"]
    format: Literal["csv", "pdf"] = "pdf"
    cadence: Literal["daily", "weekly", "monthly"] = "daily"
    recipient_email: str = Field(default="", max_length=160)
    active: bool = True


class SchedulePatch(BaseModel):
    active: bool | None = None
    cadence: Literal["daily", "weekly", "monthly"] | None = None
    recipient_email: str | None = Field(default=None, max_length=160)


@router.get("/schedules")
async def list_schedules(ctx: Financial) -> dict[str, Any]:
    rows = (
        (
            await ctx.db.execute(
                text(
                    """
                select id, dataset, format, cadence, recipient_email,
                       active, last_run_at, created_at
                from report_schedules
                where tenant_id = :tid
                order by created_at desc
                """
                ),
                {"tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .all()
    )
    return {
        "items": [
            {
                "id": str(r["id"]),
                "dataset": r["dataset"],
                "format": r["format"],
                "cadence": r["cadence"],
                "recipient_email": r["recipient_email"],
                "active": bool(r["active"]),
                "last_run_at": r["last_run_at"].isoformat() if r["last_run_at"] else None,
            }
            for r in rows
        ]
    }


@router.post("/schedules", status_code=201)
async def create_schedule(body: ScheduleCreate, ctx: Financial) -> dict[str, Any]:
    sid = uuid7()
    await ctx.db.execute(
        text(
            """
            insert into report_schedules (
              id, tenant_id, dataset, format, cadence, recipient_email, active, created_by
            )
            values (:id, :tid, :ds, :fmt, :cad, :email, :active, :uid)
            """
        ),
        {
            "id": sid,
            "tid": ctx.principal.tenant_id,
            "ds": body.dataset,
            "fmt": body.format,
            "cad": body.cadence,
            "email": body.recipient_email.strip(),
            "active": body.active,
            "uid": ctx.principal.user_id,
        },
    )
    return {
        "id": str(sid),
        "dataset": body.dataset,
        "format": body.format,
        "cadence": body.cadence,
        "recipient_email": body.recipient_email.strip(),
        "active": body.active,
        "last_run_at": None,
    }


@router.patch("/schedules/{schedule_id}")
async def patch_schedule(
    schedule_id: uuid.UUID, body: SchedulePatch, ctx: Financial
) -> dict[str, Any]:
    row = (
        (
            await ctx.db.execute(
                text(
                    """
                update report_schedules
                set active = coalesce(:active, active),
                    cadence = coalesce(:cad, cadence),
                    recipient_email = coalesce(:email, recipient_email)
                where id = :id and tenant_id = :tid
                returning id, dataset, format, cadence, recipient_email, active, last_run_at
                """
                ),
                {
                    "id": schedule_id,
                    "tid": ctx.principal.tenant_id,
                    "active": body.active,
                    "cad": body.cadence,
                    "email": body.recipient_email.strip()
                    if body.recipient_email is not None
                    else None,
                },
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {
        "id": str(row["id"]),
        "dataset": row["dataset"],
        "format": row["format"],
        "cadence": row["cadence"],
        "recipient_email": row["recipient_email"],
        "active": bool(row["active"]),
        "last_run_at": row["last_run_at"].isoformat() if row["last_run_at"] else None,
    }


@router.delete("/schedules/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: uuid.UUID, ctx: Financial) -> None:
    row = (
        await ctx.db.execute(
            text("delete from report_schedules where id = :id and tenant_id = :tid returning id"),
            {"id": schedule_id, "tid": ctx.principal.tenant_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)


@router.post("/schedules/{schedule_id}/run-now")
async def run_schedule_now(schedule_id: uuid.UUID, ctx: Financial) -> dict[str, Any]:
    row = (
        (
            await ctx.db.execute(
                text(
                    "select id, dataset, format from report_schedules "
                    "where id = :id and tenant_id = :tid"
                ),
                {"id": schedule_id, "tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)

    exported = await export_report(
        ctx=ctx, dataset=row["dataset"], format=row["format"], period="today"
    )
    updated = (
        await ctx.db.execute(
            text(
                "update report_schedules set last_run_at = now() "
                "where id = :id and tenant_id = :tid returning last_run_at"
            ),
            {"id": schedule_id, "tid": ctx.principal.tenant_id},
        )
    ).one()
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="report_schedule.ran",
        entity="report_schedule",
        entity_id=schedule_id,
        after={"dataset": row["dataset"], "format": row["format"], "channel": "log"},
    )
    return {
        "id": str(schedule_id),
        "last_run_at": updated.last_run_at.isoformat(),
        "bytes": len(exported.body),
        "channel": "log",
    }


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
