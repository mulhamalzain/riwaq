"""Sales report API (read-only). The assistant uses the same functions (app/reports)."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.models import TenantConfig
from app.config_engine.router import published_config
from app.config_engine.templates import is_service
from app.config_engine.validate import live
from app.core.deps import TenantContext, can, member, require
from app.core.messages import AI_REPORT
from app.pos.router import resolve_branch
from app.reports.service import (
    compare_periods,
    low_stock,
    period_bounds,
    riyadh_today,
    sales_summary,
    top_products,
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
