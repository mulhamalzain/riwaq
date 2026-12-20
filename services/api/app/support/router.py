"""Merchant support tickets and feature requests (M16.2, PRD 13.16)."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.deps import TenantContext, member
from app.core.ids import uuid7

router = APIRouter(prefix="/api/v1/support", tags=["support"])


class TicketIn(BaseModel):
    subject: str = Field(min_length=1, max_length=160)
    details: str = Field(min_length=1, max_length=2000)
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class FeatureRequestIn(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    source: str = Field(default="merchant", pattern="^(merchant|assistant)$")


@router.get("/tickets")
async def list_my_tickets(
    ctx: Annotated[TenantContext, Depends(member())],
) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(
            text(
                """
                select id, subject, details, status, admin_reply, created_at
                from support_tickets
                order by created_at desc
                limit 100
                """
            )
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "subject": r.subject,
                "details": r.details,
                "status": r.status,
                "admin_reply": r.admin_reply,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/tickets", status_code=201)
async def create_ticket(
    body: TicketIn,
    ctx: Annotated[TenantContext, Depends(member())],
) -> dict[str, Any]:
    tid = uuid7()
    await ctx.db.execute(
        text(
            """
            insert into support_tickets (id, tenant_id, user_id, subject, details, diagnostics)
            values (:id, :tid, :uid, :sub, :det, cast(:diag as jsonb))
            """
        ),
        {
            "id": tid,
            "tid": ctx.principal.tenant_id,
            "uid": ctx.principal.user_id,
            "sub": body.subject.strip(),
            "det": body.details.strip(),
            "diag": json.dumps(body.diagnostics, ensure_ascii=False),
        },
    )
    return {"id": str(tid), "status": "open"}


@router.post("/feature-requests", status_code=201)
async def create_feature_request(
    body: FeatureRequestIn,
    ctx: Annotated[TenantContext, Depends(member())],
) -> dict[str, Any]:
    fid = uuid7()
    await ctx.db.execute(
        text(
            """
            insert into feature_requests (id, tenant_id, user_id, title, source)
            values (:id, :tid, :uid, :title, :source)
            """
        ),
        {
            "id": fid,
            "tid": ctx.principal.tenant_id,
            "uid": ctx.principal.user_id,
            "title": body.title.strip(),
            "source": body.source,
        },
    )
    return {"id": str(fid), "status": "new"}


@router.get("/announcements")
async def list_active_announcements(
    ctx: Annotated[TenantContext, Depends(member())],
) -> dict[str, Any]:
    plan_key = (
        await ctx.db.execute(
            text("select plan_key from tenants where id = :tid"),
            {"tid": ctx.principal.tenant_id},
        )
    ).scalar_one()
    rows = (
        await ctx.db.execute(
            text(
                """
                select id, title, body, kind, target_plan, starts_at
                from platform_announcements
                where active = true
                  and starts_at <= now()
                  and (ends_at is null or ends_at >= now())
                  and (target_plan = 'all' or target_plan = :pk)
                order by starts_at desc
                limit 10
                """
            ),
            {"pk": plan_key},
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "title": r.title,
                "body": r.body,
                "kind": r.kind,
                "target_plan": r.target_plan,
                "starts_at": r.starts_at.isoformat(),
            }
            for r in rows
        ]
    }
