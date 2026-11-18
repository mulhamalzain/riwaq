"""ZATCA link health and reporting (PRD 14.2), and the tenant tax profile (VAT/CR)."""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core import audit
from app.core.deps import TenantContext, member, require
from app.core.errors import AppError
from app.zatca.service import health, report_pending

router = APIRouter(prefix="/api/v1", tags=["zatca"])

VAT = re.compile(r"^3\d{13}3$")
CR = re.compile(r"^\d{10}$")


class TenantPatch(BaseModel):
    vat_number: str | None = Field(default=None, max_length=20)
    cr_number: str | None = Field(default=None, max_length=20)


@router.get("/zatca/health")
async def zatca_health(ctx: Annotated[TenantContext, Depends(member())]) -> dict[str, Any]:
    return await health(ctx.db)


@router.post("/zatca/report")
async def zatca_report(
    ctx: Annotated[TenantContext, Depends(require("invoices.issue"))],
) -> dict[str, int]:
    return await report_pending(ctx.db)


@router.patch("/tenant")
async def update_tenant(
    body: TenantPatch, ctx: Annotated[TenantContext, Depends(require("settings.edit"))]
) -> dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    if "vat_number" in changes and changes["vat_number"] and not VAT.match(changes["vat_number"]):
        raise AppError("INVALID_VAT", status_code=422)
    if "cr_number" in changes and changes["cr_number"] and not CR.match(changes["cr_number"]):
        raise AppError("INVALID_CR", status_code=422)
    tid = ctx.principal.tenant_id
    if "vat_number" in changes:
        await ctx.db.execute(
            text("update tenants set vat_number=:v, updated_at=now() where id=:t"),
            {"v": changes["vat_number"], "t": tid},
        )
    if "cr_number" in changes:
        await ctx.db.execute(
            text("update tenants set cr_number=:v, updated_at=now() where id=:t"),
            {"v": changes["cr_number"], "t": tid},
        )
    await audit.record(
        ctx.db,
        tenant_id=tid,
        actor=ctx.principal.user_id,
        action="tenant.tax_profile",
        entity="tenant",
        entity_id=tid,
        after=changes,
    )
    row = (
        await ctx.db.execute(
            text("select vat_number, cr_number from tenants where id=:t"), {"t": tid}
        )
    ).one()
    return {"vat_number": row.vat_number, "cr_number": row.cr_number}
