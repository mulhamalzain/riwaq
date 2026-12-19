"""Platform admin endpoints (M16.1): mandatory TOTP 2FA and tenant management (Path 23)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import record as record_audit
from app.core.deps import UserDb, platform_admin, settings_of
from app.core.errors import AppError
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
