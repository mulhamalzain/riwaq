"""Authentication (PRD 13.1, 16): phone OTP or email+password; short access JWT plus a
rotating refresh token in an HttpOnly cookie; reuse of a rotated token revokes its family."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.sms import SmsSender
from app.core.config import Settings
from app.core.deps import (
    UserDb,
    authenticated,
    check_csrf,
    limiter_of,
    public,
    settings_of,
)
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.ratelimit import enforce
from app.core.security import (
    AccessClaims,
    hash_otp,
    hash_token,
    issue_access,
    new_otp,
    new_refresh_token,
    same,
    verify_password,
)
from app.core.types import Email, Phone

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

COOKIE = "riwaq_refresh"
COOKIE_PATH = "/api/v1/auth"


class OtpRequest(BaseModel):
    phone: Phone


class OtpVerify(BaseModel):
    phone: Phone
    code: str = Field(pattern=r"^\d{6}$")


class PasswordLogin(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class SelectTenant(BaseModel):
    tenant_id: uuid.UUID


def sms_of(request: Request) -> SmsSender:
    sms: SmsSender = request.app.state.sms
    return sms


async def memberships(db: AsyncSession, user_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = await db.execute(text("select * from auth_user_memberships(:u)"), {"u": user_id})
    return [
        {
            "tenant_id": str(r.tenant_id),
            "name": r.tenant_name,
            "status": r.tenant_status,
            "role_key": r.role_key,
        }
        for r in rows
    ]


async def start_session(
    db: AsyncSession,
    settings: Settings,
    response: Response,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID | None = None,
    family_id: uuid.UUID | None = None,
) -> str:
    raw, digest = new_refresh_token()
    await db.execute(
        text(
            """
            insert into refresh_tokens (id, user_id, family_id, token_hash, tenant_id, expires_at)
            values (:id, :u, :f, :h, :t, :exp)
            """
        ),
        {
            "id": uuid7(),
            "u": user_id,
            "f": family_id or uuid7(),
            "h": digest,
            "t": tenant_id,
            "exp": datetime.now(UTC) + timedelta(days=settings.refresh_ttl_days),
        },
    )
    response.set_cookie(
        COOKIE,
        raw,
        max_age=settings.refresh_ttl_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path=COOKIE_PATH,
    )
    return issue_access(settings, user_id, tenant_id)


async def _login_payload(
    db: AsyncSession, settings: Settings, response: Response, user_id: uuid.UUID
) -> dict[str, Any]:
    access = await start_session(db, settings, response, user_id)
    user = (
        await db.execute(
            text(
                "select id, phone, email, display_name, is_platform_admin, totp_enabled "
                "from users where id=:u"
            ),
            {"u": user_id},
        )
    ).one()
    return {
        "access_token": access,
        "user": {
            "id": str(user.id),
            "phone": user.phone,
            "email": user.email,
            "display_name": user.display_name,
            "is_platform_admin": bool(user.is_platform_admin),
            "totp_enabled": bool(user.totp_enabled),
        },
        "memberships": await memberships(db, user_id),
    }


@router.post("/otp/request", status_code=204, dependencies=[Depends(public())])
async def request_otp(body: OtpRequest, request: Request, db: UserDb) -> None:
    settings = settings_of(request)
    await enforce(limiter_of(request), f"otp:{body.phone}", limit=3, window_s=600)
    code = new_otp()
    await db.execute(
        text("insert into otp_codes (id, phone, code_hash, expires_at) values (:id, :p, :h, :exp)"),
        {
            "id": uuid7(),
            "p": body.phone,
            "h": hash_otp(settings, body.phone, code),
            "exp": datetime.now(UTC) + timedelta(seconds=settings.otp_ttl_seconds),
        },
    )
    await sms_of(request).send(body.phone, f"رمز التحقق في رِواق: {code}. لا تشاركه مع أحد.")


@router.post("/otp/verify", dependencies=[Depends(public())])
async def verify_otp(
    body: OtpVerify, request: Request, response: Response, db: UserDb
) -> dict[str, Any]:
    settings = settings_of(request)
    await enforce(limiter_of(request), f"otp-verify:{body.phone}", limit=10, window_s=600)
    row = (
        await db.execute(
            text(
                """
                select id, code_hash, attempts, expires_at from otp_codes
                where phone=:p and consumed_at is null
                order by created_at desc limit 1 for update
                """
            ),
            {"p": body.phone},
        )
    ).first()
    if row is None or row.expires_at < datetime.now(UTC):
        raise AppError("OTP_EXPIRED", status_code=400)
    if row.attempts >= settings.otp_max_attempts:
        raise AppError("OTP_EXPIRED", status_code=400)
    if not same(row.code_hash, hash_otp(settings, body.phone, body.code)):
        await db.execute(
            text("update otp_codes set attempts = attempts + 1 where id=:id"), {"id": row.id}
        )
        await db.commit()  # keep the attempt count even though we raise
        raise AppError("INVALID_OTP", status_code=400)
    await db.execute(text("update otp_codes set consumed_at = now() where id=:id"), {"id": row.id})
    user_id = (
        await db.execute(
            text("select id from users where phone=:p and deleted_at is null"), {"p": body.phone}
        )
    ).scalar()
    if user_id is None:
        user_id = uuid7()
        await db.execute(
            text("insert into users (id, phone) values (:id, :p)"), {"id": user_id, "p": body.phone}
        )
    return await _login_payload(db, settings, response, user_id)


@router.post("/password/login", dependencies=[Depends(public())])
async def password_login(
    body: PasswordLogin, request: Request, response: Response, db: UserDb
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"login:{body.email}", limit=5, window_s=60)
    row = (
        await db.execute(
            text("select id, password_hash from users where email=:e and deleted_at is null"),
            {"e": body.email},
        )
    ).first()
    if not verify_password(row.password_hash if row else None, body.password) or row is None:
        raise AppError("INVALID_CREDENTIALS", status_code=401)
    return await _login_payload(db, settings_of(request), response, row.id)


@router.post("/refresh", dependencies=[Depends(public()), Depends(check_csrf)])
async def refresh(request: Request, response: Response, db: UserDb) -> dict[str, Any]:
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise AppError("SESSION_EXPIRED", status_code=401)
    row = (
        await db.execute(
            text(
                """
                select id, user_id, family_id, tenant_id, expires_at, revoked_at
                from refresh_tokens where token_hash=:h for update
                """
            ),
            {"h": hash_token(raw)},
        )
    ).first()
    if row is None:
        raise AppError("SESSION_EXPIRED", status_code=401)
    if row.revoked_at is not None:
        # A rotated token came back: assume theft and end the whole session family.
        await db.execute(
            text(
                "update refresh_tokens set revoked_at = now() "
                "where family_id=:f and revoked_at is null"
            ),
            {"f": row.family_id},
        )
        await db.commit()
        raise AppError("SESSION_EXPIRED", status_code=401)
    if row.expires_at < datetime.now(UTC):
        raise AppError("SESSION_EXPIRED", status_code=401)
    if row.tenant_id is not None:
        t_row = (
            await db.execute(
                text("select status, suspended_reason from tenants where id=:tid"),
                {"tid": row.tenant_id},
            )
        ).first()
        if t_row is not None and t_row.status == "suspended":
            await db.execute(
                text("update refresh_tokens set revoked_at = now() where id=:id"),
                {"id": row.id},
            )
            await db.commit()
            if t_row.suspended_reason:
                raise AppError(
                    "TENANT_SUSPENDED_REASON",
                    status_code=403,
                    reason=t_row.suspended_reason,
                )
            raise AppError("TENANT_SUSPENDED", status_code=403)
    await db.execute(
        text("update refresh_tokens set revoked_at = now() where id=:id"), {"id": row.id}
    )
    access = await start_session(
        db, settings_of(request), response, row.user_id, row.tenant_id, row.family_id
    )
    return {"access_token": access}


@router.post("/logout", status_code=204, dependencies=[Depends(public()), Depends(check_csrf)])
async def logout(request: Request, response: Response, db: UserDb) -> None:
    raw = request.cookies.get(COOKIE)
    if raw:
        await db.execute(
            text(
                "update refresh_tokens set revoked_at = now() "
                "where token_hash=:h and revoked_at is null"
            ),
            {"h": hash_token(raw)},
        )
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.post("/logout-all", status_code=204, dependencies=[Depends(check_csrf)])
async def logout_all(
    claims: Annotated[AccessClaims, Depends(authenticated())], response: Response, db: UserDb
) -> None:
    await db.execute(
        text(
            "update refresh_tokens set revoked_at = now() where user_id=:u and revoked_at is null"
        ),
        {"u": claims.user_id},
    )
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.post("/select-tenant")
async def select_tenant(
    body: SelectTenant,
    claims: Annotated[AccessClaims, Depends(authenticated())],
    request: Request,
    response: Response,
    db: UserDb,
) -> dict[str, Any]:
    mine = {m["tenant_id"]: m for m in await memberships(db, claims.user_id)}
    chosen = mine.get(str(body.tenant_id))
    if chosen is None:
        raise AppError("NOT_FOUND", status_code=404)
    if chosen["status"] == "suspended":
        reason_row = (
            await db.execute(
                text("select suspended_reason from tenants where id=:tid"),
                {"tid": body.tenant_id},
            )
        ).first()
        reason = reason_row.suspended_reason if reason_row else ""
        if reason:
            raise AppError("TENANT_SUSPENDED_REASON", status_code=403, reason=reason)
        raise AppError("TENANT_SUSPENDED", status_code=403)
    access = await start_session(db, settings_of(request), response, claims.user_id, body.tenant_id)
    return {"access_token": access, "tenant": chosen}
