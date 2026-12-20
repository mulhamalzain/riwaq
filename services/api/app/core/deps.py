"""Request context: who is calling, which tenant, and what they may do (PRD 8.1, 8.4).

Every route declares exactly one access level through a dependency carrying a marker
that scripts/check_permissions.py verifies:
  public()            no login (health, auth endpoints)
  authenticated()     logged-in user, no tenant needed (choose/create tenant, profile)
  member()            any active member of the current tenant
  require("perm")     member holding that permission (calls can())
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import AppError
from app.core.permissions import DEFAULT_ROLES
from app.core.ratelimit import RateLimiter
from app.core.security import AccessClaims, decode_access
from app.db.tenancy import bind_tenant


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    role_key: str
    permissions: frozenset[str]
    branch_ids: tuple[uuid.UUID, ...] = field(default=())


def can(principal: Principal, permission: str) -> bool:
    """The single permission check used by every route (PRD 8.4)."""
    return permission in principal.permissions


@dataclass
class TenantContext:
    principal: Principal
    db: AsyncSession


# ------------------------------------------------------------------ app-level services


def settings_of(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def engine_of(request: Request) -> AsyncEngine:
    engine: AsyncEngine = request.app.state.engine
    return engine


def limiter_of(request: Request) -> RateLimiter:
    limiter: RateLimiter = request.app.state.limiter
    return limiter


async def user_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Transaction for platform tables only (no tenant bound: tenant tables return 0 rows)."""
    maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        yield session


UserDb = Annotated[AsyncSession, Depends(user_db, scope="function")]


def mark(fn: Callable[..., Any], **attrs: object) -> Callable[..., Any]:
    for key, value in attrs.items():
        setattr(fn, key, value)
    return fn


# ------------------------------------------------------------------------- markers


def public() -> Callable[[], Awaitable[None]]:
    async def _public() -> None:
        return None

    return mark(_public, riwaq_access="public")


def _claims(request: Request) -> AccessClaims:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise AppError("SESSION_EXPIRED", status_code=401)
    return decode_access(settings_of(request), token)


def authenticated() -> Callable[[Request], Awaitable[AccessClaims]]:
    async def _authenticated(request: Request) -> AccessClaims:
        return _claims(request)

    return mark(_authenticated, riwaq_access="authenticated")


async def _tenant_context(request: Request) -> AsyncIterator[TenantContext]:
    claims = _claims(request)
    if claims.tenant_id is None:
        raise AppError("PERMISSION_DENIED", status_code=403)
    maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with maker() as session, session.begin():
        await bind_tenant(session, claims.tenant_id)
        row = (
            await session.execute(
                text(
                    """
                    select t.status, r.key, r.permissions, r.is_system, m.branch_ids,
                           (ts.status = 'past_due' and ts.grace_until < now()) as grace_expired
                    from memberships m
                    join roles r on r.id = m.role_id
                    join tenants t on t.id = m.tenant_id
                    left join tenant_subscriptions ts on ts.tenant_id = t.id
                    where m.user_id = :u and m.tenant_id = :t
                      and m.deleted_at is null and m.status = 'active'
                    """
                ),
                {"u": claims.user_id, "t": claims.tenant_id},
            )
        ).first()
        if row is None:
            raise AppError("PERMISSION_DENIED", status_code=403)
        if row.status == "suspended":
            raise AppError("TENANT_SUSPENDED", status_code=403)
        if (row.status == "read_only" or bool(row.grace_expired)) and request.method in {
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        }:
            path = request.url.path
            if not (path.startswith("/api/v1/billing") or path.startswith("/api/v1/auth")):
                raise AppError("TENANT_READ_ONLY", status_code=403)
        # System roles take permissions from code so new permissions reach existing
        # tenants on upgrade; custom roles use exactly what the owner stored.
        if row.is_system and row.key in DEFAULT_ROLES:
            permissions = DEFAULT_ROLES[row.key][1]
        else:
            permissions = frozenset(row.permissions)
        principal = Principal(
            user_id=claims.user_id,
            tenant_id=claims.tenant_id,
            role_key=row.key,
            permissions=permissions,
            branch_ids=tuple(row.branch_ids),
        )
        yield TenantContext(principal=principal, db=session)


def member() -> Callable[..., Awaitable[TenantContext]]:
    async def _member(
        ctx: Annotated[TenantContext, Depends(_tenant_context, scope="function")],
    ) -> TenantContext:
        return ctx

    return mark(_member, riwaq_access="member")


def require(permission: str) -> Callable[..., Awaitable[TenantContext]]:
    from app.core.permissions import PERMISSIONS

    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission: {permission}")

    async def _require(
        ctx: Annotated[TenantContext, Depends(_tenant_context, scope="function")],
    ) -> TenantContext:
        if not can(ctx.principal, permission):
            raise AppError("PERMISSION_DENIED", status_code=403)
        return ctx

    return mark(_require, riwaq_access="permission", riwaq_permission=permission)


def platform_admin(*, require_2fa: bool = True) -> Callable[[Request], Awaitable[AccessClaims]]:
    async def _platform_admin(request: Request) -> AccessClaims:
        claims = _claims(request)
        maker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
        async with maker() as session, session.begin():
            row = (
                await session.execute(
                    text(
                        "select is_platform_admin from users where id = :uid and deleted_at is null"
                    ),
                    {"uid": claims.user_id},
                )
            ).first()
        if row is None or not row.is_platform_admin:
            raise AppError("PERMISSION_DENIED", status_code=403)
        if require_2fa and not claims.two_fa_verified:
            raise AppError("TWO_FA_REQUIRED", status_code=403)
        return claims

    return mark(_platform_admin, riwaq_access="platform_admin")


def check_csrf(request: Request) -> None:
    """Cookie-authenticated routes need a custom header, which cross-site forms cannot send."""
    if request.headers.get("x-riwaq-csrf") != "1":
        raise AppError("CSRF_FAILED", status_code=403)
