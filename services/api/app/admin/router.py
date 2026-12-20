"""Platform admin endpoints (M16.1): mandatory TOTP 2FA and tenant management (Path 23)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import record as record_audit
from app.core.deps import UserDb, platform_admin, settings_of
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.security import AccessClaims, issue_access
from app.core.totp import generate_secret, otpauth_uri, verify_totp
from app.db.tenancy import bind_tenant

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class TwoFaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class SuspendIn(BaseModel):
    reason: str = Field(min_length=2, max_length=240)


@router.get("/2fa/status")
async def status_2fa(
    claims: Annotated[AccessClaims, Depends(platform_admin(require_2fa=False))],
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text("select totp_enabled from users where id = :id"),
            {"id": claims.user_id},
        )
    ).one()
    return {
        "is_platform_admin": True,
        "totp_enabled": bool(row.totp_enabled),
        "two_fa_verified": bool(claims.two_fa_verified),
    }


@router.post("/2fa/setup")
async def setup_2fa(
    claims: Annotated[AccessClaims, Depends(platform_admin(require_2fa=False))],
    db: UserDb,
) -> dict[str, str]:
    row = (
        await db.execute(
            text("select phone, email, totp_secret from users where id=:id"),
            {"id": claims.user_id},
        )
    ).one()
    secret = row.totp_secret or generate_secret()
    if not row.totp_secret:
        await db.execute(
            text("update users set totp_secret = :s where id = :id"),
            {"s": secret, "id": claims.user_id},
        )
    account = row.email or row.phone or str(claims.user_id)
    return {"secret": secret, "otpauth_uri": otpauth_uri(secret, account)}


@router.post("/2fa/verify")
async def verify_2fa(
    body: TwoFaVerifyIn,
    claims: Annotated[AccessClaims, Depends(platform_admin(require_2fa=False))],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text("select totp_secret from users where id = :id"),
            {"id": claims.user_id},
        )
    ).one()
    if not verify_totp(row.totp_secret, body.code):
        raise AppError("TWO_FA_INVALID", status_code=400)
    await db.execute(
        text("update users set totp_enabled = true where id = :id"),
        {"id": claims.user_id},
    )
    token = issue_access(
        settings_of(request),
        claims.user_id,
        claims.tenant_id,
        two_fa_verified=True,
    )
    return {"access_token": token, "two_fa_verified": True}


@router.get("/tenants")
async def list_tenants(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
    q: str = Query(default="", max_length=120),
    status: str = Query(default="", max_length=20),
    plan_key: str = Query(default="", max_length=20),
) -> dict[str, Any]:
    q_clean = q.strip()
    rows = (
        await db.execute(
            text(
                """
                select
                  t.id,
                  t.name,
                  t.business_type,
                  t.plan_key,
                  t.status,
                  t.suspended_reason,
                  t.suspended_at,
                  t.created_at,
                  (
                    select count(*) from branches b
                    where b.tenant_id = t.id and b.deleted_at is null
                  ) as branches_count
                from tenants t
                where t.deleted_at is null
                  and (:q = '' or t.name ilike :q_like or t.business_type ilike :q_like
                       or t.slug ilike :q_like)
                  and (:status = '' or t.status = :status)
                  and (:plan_key = '' or t.plan_key = :plan_key)
                order by t.created_at desc
                limit 200
                """
            ),
            {
                "q": q_clean,
                "q_like": f"%{q_clean}%",
                "status": status.strip(),
                "plan_key": plan_key.strip(),
            },
        )
    ).all()

    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "business_type": r.business_type,
                "plan_key": r.plan_key,
                "status": r.status,
                "suspended_reason": r.suspended_reason,
                "suspended_at": r.suspended_at.isoformat() if r.suspended_at else None,
                "created_at": r.created_at.isoformat(),
                "branches_count": int(r.branches_count),
            }
            for r in rows
        ]
    }


async def _write_admin_audit(
    request: Request,
    tenant_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    action: str,
    after: dict[str, Any],
) -> None:
    maker = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, tenant_id)
        await record_audit(
            session,
            tenant_id=tenant_id,
            actor=actor_user_id,
            action=action,
            entity="tenant",
            entity_id=tenant_id,
            after=after,
        )


@router.post("/tenants/{tenant_id}/suspend")
async def suspend_tenant(
    tenant_id: uuid.UUID,
    body: SuspendIn,
    claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    reason = body.reason.strip()
    row = (
        await db.execute(
            text(
                """
                update tenants
                set status = 'suspended', suspended_reason = :reason, suspended_at = now(),
                    updated_at = now()
                where id = :tid and deleted_at is null
                returning id, status, suspended_reason
                """
            ),
            {"tid": tenant_id, "reason": reason},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)

    await db.execute(
        text(
            "update refresh_tokens set revoked_at = now() "
            "where tenant_id = :tid and revoked_at is null"
        ),
        {"tid": tenant_id},
    )
    await _write_admin_audit(
        request,
        tenant_id,
        claims.user_id,
        "admin.tenant.suspend",
        {"status": "suspended", "reason": reason},
    )
    return {"id": str(row.id), "status": row.status, "suspended_reason": row.suspended_reason}


@router.post("/tenants/{tenant_id}/reactivate")
async def reactivate_tenant(
    tenant_id: uuid.UUID,
    claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                """
                update tenants
                set status = 'active', suspended_reason = '', suspended_at = null,
                    updated_at = now()
                where id = :tid and deleted_at is null
                returning id, status
                """
            ),
            {"tid": tenant_id},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)

    await _write_admin_audit(
        request,
        tenant_id,
        claims.user_id,
        "admin.tenant.reactivate",
        {"status": "active"},
    )
    return {"id": str(row.id), "status": row.status}


# ------------------------------------------------------------------ M16.2 Plans, Leads & Support


class PlanPatchIn(BaseModel):
    monthly_halalas: int | None = Field(default=None, ge=0, le=10_000_000)
    annual_halalas: int | None = Field(default=None, ge=0, le=100_000_000)
    extra_branch_halalas: int | None = Field(default=None, ge=0, le=10_000_000)
    ai_edits_per_day: int | None = Field(default=None, ge=0, le=100_000)
    ai_questions_per_day: int | None = Field(default=None, ge=0, le=100_000)
    max_products: int | None = Field(default=None, ge=1, le=1_000_000)
    active: bool | None = None


class LeadPatchIn(BaseModel):
    status: str = Field(pattern="^(new|contacted|closed)$")
    notes: str = Field(default="", max_length=300)


class TicketPatchIn(BaseModel):
    status: str = Field(pattern="^(open|in_progress|resolved|closed)$")
    admin_reply: str = Field(default="", max_length=1000)


class FeaturePatchIn(BaseModel):
    status: str = Field(pattern="^(new|planned|shipped|declined)$")


@router.get("/plans")
async def admin_list_plans(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                select key, name, monthly_halalas, annual_halalas, extra_branch_halalas,
                       ai_edits_per_day, ai_questions_per_day, max_products, active
                from plans
                order by monthly_halalas asc
                """
            )
        )
    ).all()
    return {
        "items": [
            {
                "key": r.key,
                "name": r.name,
                "monthly_halalas": int(r.monthly_halalas),
                "annual_halalas": int(r.annual_halalas),
                "extra_branch_halalas": int(r.extra_branch_halalas),
                "ai_edits_per_day": int(r.ai_edits_per_day),
                "ai_questions_per_day": int(r.ai_questions_per_day),
                "max_products": int(r.max_products) if r.max_products is not None else None,
                "active": bool(r.active),
            }
            for r in rows
        ]
    }


@router.patch("/plans/{plan_key}")
async def admin_update_plan(
    plan_key: str,
    body: PlanPatchIn,
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                """
                update plans
                set monthly_halalas = coalesce(:m, monthly_halalas),
                    annual_halalas = coalesce(:a, annual_halalas),
                    extra_branch_halalas = coalesce(:eb, extra_branch_halalas),
                    ai_edits_per_day = coalesce(:ed, ai_edits_per_day),
                    ai_questions_per_day = coalesce(:qd, ai_questions_per_day),
                    max_products = coalesce(:mp, max_products),
                    active = coalesce(:act, active),
                    updated_at = now()
                where key = :k
                returning key, name, monthly_halalas, annual_halalas, extra_branch_halalas,
                          ai_edits_per_day, ai_questions_per_day, max_products, active
                """
            ),
            {
                "k": plan_key,
                "m": body.monthly_halalas,
                "a": body.annual_halalas,
                "eb": body.extra_branch_halalas,
                "ed": body.ai_edits_per_day,
                "qd": body.ai_questions_per_day,
                "mp": body.max_products,
                "act": body.active,
            },
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {
        "key": row.key,
        "name": row.name,
        "monthly_halalas": int(row.monthly_halalas),
        "annual_halalas": int(row.annual_halalas),
        "extra_branch_halalas": int(row.extra_branch_halalas),
        "ai_edits_per_day": int(row.ai_edits_per_day),
        "ai_questions_per_day": int(row.ai_questions_per_day),
        "max_products": int(row.max_products) if row.max_products is not None else None,
        "active": bool(row.active),
    }


@router.get("/leads")
async def admin_list_leads(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                select id, name, phone, business_name, business_type, status, notes, created_at
                from contact_leads
                order by created_at desc
                limit 200
                """
            )
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "phone": r.phone,
                "business_name": r.business_name,
                "business_type": r.business_type,
                "status": r.status,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.patch("/leads/{lead_id}")
async def admin_update_lead(
    lead_id: uuid.UUID,
    body: LeadPatchIn,
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                """
                update contact_leads
                set status = :st, notes = :notes
                where id = :id
                returning id, status, notes
                """
            ),
            {"id": lead_id, "st": body.status, "notes": body.notes.strip()},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {"id": str(row.id), "status": row.status, "notes": row.notes}


@router.get("/support/tickets")
async def admin_list_tickets(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    tenants = (
        await db.execute(
            text("select id, name from tenants where deleted_at is null order by created_at desc")
        )
    ).all()
    items: list[dict[str, Any]] = []
    maker = request.app.state.sessionmaker
    for t in tenants:
        async with maker() as session, session.begin():
            await bind_tenant(session, t.id)
            rows = (
                await session.execute(
                    text(
                        """
                        select id, subject, details, status, admin_reply, created_at
                        from support_tickets
                        order by created_at desc
                        limit 50
                        """
                    )
                )
            ).all()
            for r in rows:
                items.append(
                    {
                        "id": str(r.id),
                        "tenant_id": str(t.id),
                        "tenant_name": t.name,
                        "subject": r.subject,
                        "details": r.details,
                        "status": r.status,
                        "admin_reply": r.admin_reply,
                        "created_at": r.created_at.isoformat(),
                    }
                )
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"items": items[:200]}


@router.patch("/support/tickets/{tenant_id}/{ticket_id}")
async def admin_update_ticket(
    tenant_id: uuid.UUID,
    ticket_id: uuid.UUID,
    body: TicketPatchIn,
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
) -> dict[str, Any]:
    maker = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, tenant_id)
        row = (
            await session.execute(
                text(
                    """
                    update support_tickets
                    set status = :st, admin_reply = :reply, updated_at = now()
                    where id = :id
                    returning id, status, admin_reply
                    """
                ),
                {"id": ticket_id, "st": body.status, "reply": body.admin_reply.strip()},
            )
        ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {"id": str(row.id), "status": row.status, "admin_reply": row.admin_reply}


@router.get("/support/feature-requests")
async def admin_list_feature_requests(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    tenants = (
        await db.execute(
            text("select id, name from tenants where deleted_at is null order by created_at desc")
        )
    ).all()
    items: list[dict[str, Any]] = []
    maker = request.app.state.sessionmaker
    for t in tenants:
        async with maker() as session, session.begin():
            await bind_tenant(session, t.id)
            rows = (
                await session.execute(
                    text(
                        """
                        select id, title, source, status, created_at
                        from feature_requests
                        order by created_at desc
                        limit 50
                        """
                    )
                )
            ).all()
            for r in rows:
                items.append(
                    {
                        "id": str(r.id),
                        "tenant_id": str(t.id),
                        "tenant_name": t.name,
                        "title": r.title,
                        "source": r.source,
                        "status": r.status,
                        "created_at": r.created_at.isoformat(),
                    }
                )
    items.sort(key=lambda x: x["created_at"], reverse=True)
    return {"items": items[:200]}


@router.patch("/support/feature-requests/{tenant_id}/{req_id}")
async def admin_update_feature_request(
    tenant_id: uuid.UUID,
    req_id: uuid.UUID,
    body: FeaturePatchIn,
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
) -> dict[str, Any]:
    maker = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, tenant_id)
        row = (
            await session.execute(
                text(
                    """
                    update feature_requests
                    set status = :st
                    where id = :id
                    returning id, status
                    """
                ),
                {"id": req_id, "st": body.status},
            )
        ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {"id": str(row.id), "status": row.status}


# ------------------------------------------------------------------ M16.3 Overview & Impersonate


class ImpersonateIn(BaseModel):
    owner_consent: bool
    reason: str = Field(min_length=2, max_length=240)


@router.get("/overview")
async def admin_overview(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    db_status = "operational"
    try:
        await db.execute(text("select 1"))
    except Exception:
        db_status = "degraded"

    redis_status = "operational"
    redis = getattr(request.app.state, "redis", None)
    if redis is not None:
        try:
            await redis.ping()
        except Exception:
            redis_status = "degraded"

    storage_status = (
        "operational" if getattr(request.app.state, "storage", None) is not None else "degraded"
    )

    tenants = (
        await db.execute(
            text(
                """
                select t.id, t.name, t.plan_key,
                       coalesce(p.ai_edits_per_day, 0) + coalesce(p.ai_questions_per_day, 0)
                         as daily_quota
                from tenants t
                left join plans p on p.key = t.plan_key
                where t.deleted_at is null
                order by t.created_at desc
                limit 100
                """
            )
        )
    ).all()

    total_invoices = 0
    pending_count = 0
    ai_usage: list[dict[str, Any]] = []
    maker = request.app.state.sessionmaker

    for t in tenants:
        async with maker() as session, session.begin():
            await bind_tenant(session, t.id)
            z_row = (
                await session.execute(
                    text(
                        """
                        select
                          count(*) as total,
                          count(*) filter (where status not in ('reported', 'cleared')) as pending
                        from zatca_documents
                        """
                    )
                )
            ).one()
            total_invoices += int(z_row.total)
            pending_count += int(z_row.pending)

            ai_row = (
                await session.execute(
                    text(
                        """
                        select
                          count(*) filter (where created_at >= date_trunc('day', now())) as daily,
                          count(*) filter (where created_at >= now() - interval '30 days')
                            as monthly
                        from ai_calls
                        """
                    )
                )
            ).one()
            monthly = int(ai_row.monthly)
            ai_usage.append(
                {
                    "tenant_id": str(t.id),
                    "tenant_name": t.name,
                    "plan_key": t.plan_key,
                    "daily_calls": int(ai_row.daily),
                    "monthly_calls": monthly,
                    "daily_quota": int(t.daily_quota),
                    "estimated_cost_halalas": monthly * 5,
                }
            )

    return {
        "health": {
            "database": db_status,
            "redis": redis_status,
            "storage": storage_status,
            "zatca": {
                "total_invoices": total_invoices,
                "pending_count": pending_count,
            },
        },
        "ai_usage": ai_usage,
    }


@router.post("/tenants/{tenant_id}/impersonate")
async def impersonate_readonly(
    tenant_id: uuid.UUID,
    body: ImpersonateIn,
    claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    if not body.owner_consent:
        raise AppError("CONSENT_REQUIRED", status_code=400)

    t_row = (
        await db.execute(
            text(
                "select id, name, business_type, plan_key, status from tenants "
                "where id = :tid and deleted_at is null"
            ),
            {"tid": tenant_id},
        )
    ).first()
    if t_row is None:
        raise AppError("NOT_FOUND", status_code=404)

    maker = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, tenant_id)
        await record_audit(
            session,
            tenant_id=tenant_id,
            actor=claims.user_id,
            action="admin.impersonate.start",
            entity="tenant",
            entity_id=tenant_id,
            after={"read_only": True, "reason": body.reason.strip()},
        )
        branches_count = (
            await session.execute(text("select count(*) from branches where deleted_at is null"))
        ).scalar_one()
        products_count = (
            await session.execute(text("select count(*) from products where deleted_at is null"))
        ).scalar_one()
        orders_today = (
            await session.execute(
                text("select count(*) from orders where created_at >= date_trunc('day', now())")
            )
        ).scalar_one()

    return {
        "read_only": True,
        "expires_in_minutes": 15,
        "tenant": {
            "id": str(t_row.id),
            "name": t_row.name,
            "business_type": t_row.business_type,
            "plan_key": t_row.plan_key,
            "status": t_row.status,
        },
        "summary": {
            "branches_count": int(branches_count),
            "products_count": int(products_count),
            "orders_today_count": int(orders_today),
        },
    }


# ------------------------------------------------------------------ M16.6 Announcements & Templates


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=500)
    kind: str = Field(default="info", pattern="^(info|warning|update)$")
    target_plan: str = Field(default="all", pattern="^(all|start|growth)$")


class AnnouncementPatchIn(BaseModel):
    active: bool


class TemplatePatchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=400)


@router.get("/announcements")
async def admin_list_announcements(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                select id, title, body, kind, target_plan, active, starts_at, ends_at
                from platform_announcements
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
                "title": r.title,
                "body": r.body,
                "kind": r.kind,
                "target_plan": r.target_plan,
                "active": bool(r.active),
                "starts_at": r.starts_at.isoformat(),
                "ends_at": r.ends_at.isoformat() if r.ends_at else None,
            }
            for r in rows
        ]
    }


@router.post("/announcements", status_code=201)
async def admin_create_announcement(
    body: AnnouncementIn,
    claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    aid = uuid7()
    await db.execute(
        text(
            """
            insert into platform_announcements
              (id, title, body, kind, target_plan, created_by)
            values (:id, :title, :body, :kind, :tp, :uid)
            """
        ),
        {
            "id": aid,
            "title": body.title.strip(),
            "body": body.body.strip(),
            "kind": body.kind,
            "tp": body.target_plan,
            "uid": claims.user_id,
        },
    )
    return {
        "id": str(aid),
        "title": body.title.strip(),
        "body": body.body.strip(),
        "kind": body.kind,
        "target_plan": body.target_plan,
        "active": True,
    }


@router.patch("/announcements/{ann_id}")
async def admin_toggle_announcement(
    ann_id: uuid.UUID,
    body: AnnouncementPatchIn,
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                "update platform_announcements set active = :act where id = :id "
                "returning id, active"
            ),
            {"id": ann_id, "act": body.active},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {"id": str(row.id), "active": bool(row.active)}


def _load_templates_meta() -> list[dict[str, str]]:
    import json as _json

    root = next(
        (p / "templates" for p in Path(__file__).resolve().parents if (p / "templates").exists()),
        Path("/srv/templates"),
    )
    bt = _json.loads((root / "business_types.json").read_text(encoding="utf-8"))
    prof = _json.loads((root / "profiles.json").read_text(encoding="utf-8"))
    profiles = prof.get("profiles", {})
    out: list[dict[str, str]] = []
    for g in bt.get("groups", []):
        for item in g.get("types", []):
            k = item["key"]
            p = profiles.get(k, {})
            out.append(
                {
                    "key": k,
                    "name": item["name"],
                    "description": "",
                    "kind": str(p.get("kind", "product")),
                }
            )
    return out


@router.get("/templates")
async def admin_list_templates(
    _claims: Annotated[AccessClaims, Depends(platform_admin())],
    db: UserDb,
) -> dict[str, Any]:
    base = _load_templates_meta()
    overrides = {
        r.key: r
        for r in (
            await db.execute(text("select key, name, description from platform_template_overrides"))
        ).all()
    }
    for item in base:
        ov = overrides.get(item["key"])
        if ov is not None:
            item["name"] = ov.name
            item["description"] = ov.description
    return {"items": base}


@router.patch("/templates/{tpl_key}")
async def admin_update_template(
    tpl_key: str,
    body: TemplatePatchIn,
    claims: Annotated[AccessClaims, Depends(platform_admin())],
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    known = {x["key"] for x in _load_templates_meta()}
    if tpl_key not in known:
        raise AppError("NOT_FOUND", status_code=404)
    await db.execute(
        text(
            """
            insert into platform_template_overrides (key, name, description, updated_by, updated_at)
            values (:k, :n, :d, :uid, now())
            on conflict (key) do update
              set name = excluded.name,
                  description = excluded.description,
                  updated_by = excluded.updated_by,
                  updated_at = now()
            """
        ),
        {
            "k": tpl_key,
            "n": body.name.strip(),
            "d": body.description.strip(),
            "uid": claims.user_id,
        },
    )
    first_tid = (
        await db.execute(text("select id from tenants where deleted_at is null limit 1"))
    ).scalar()
    if first_tid is not None:
        await _write_admin_audit(
            request,
            first_tid,
            claims.user_id,
            f"admin.template.update:{tpl_key}",
            {"key": tpl_key, "name": body.name.strip()},
        )
    return {"key": tpl_key, "name": body.name.strip(), "description": body.description.strip()}
