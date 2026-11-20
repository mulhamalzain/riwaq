"""Sales report API (read-only). The assistant uses the same functions (app/reports)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from app.core.deps import TenantContext, require
from app.core.messages import AI_REPORT
from app.pos.router import resolve_branch
from app.reports.service import period_bounds, sales_summary

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])
Financial = Annotated[TenantContext, Depends(require("reports.financial"))]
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
