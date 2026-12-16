"""Tenants, branches, roles, staff and the activity log (PRD 8, 13.1, 13.11)."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.router import start_session
from app.config_engine.router import initialize_config
from app.config_engine.templates import business_types, needs_preview, profile
from app.core import audit
from app.core.deps import (
    TenantContext,
    UserDb,
    authenticated,
    member,
    require,
    settings_of,
)
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import VALIDATION_MESSAGES
from app.core.permissions import DEFAULT_ROLES, PERMISSIONS, unknown_permissions
from app.core.security import AccessClaims, hash_password
from app.core.types import Email, Phone
from app.db.tenancy import bind_tenant
from app.pos.router import seed_catalog
from app.pos.tickets import seed_tables

router = APIRouter(prefix="/api/v1", tags=["tenancy"])

Member = Annotated[TenantContext, Depends(member())]
MAIN_BRANCH = "الفرع الرئيسي"


# ------------------------------------------------------------------------- schemas


Need = Literal[
    "pos", "inventory", "appointments", "delivery", "subscriptions", "credit", "weighing", "expiry"
]


class NeedsIn(BaseModel):
    """M9.6 (PRD 11.3): what «نشاط آخر» needs, from parts that are built."""

    needs: list[Need] = Field(max_length=12)


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    business_type: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    description: str | None = Field(default=None, max_length=300)
    needs: list[Need] | None = Field(default=None, max_length=12)


HHMM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"


class BranchIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    # M11.11: working hours (Riyadh time); none = not stated.
    opens: str | None = Field(default=None, pattern=HHMM)
    closes: str | None = Field(default=None, pattern=HHMM)


class BranchPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = Field(default=None, max_length=300)
    opens: str | None = Field(default=None, pattern=HHMM)
    closes: str | None = Field(default=None, pattern=HHMM)
    active: bool | None = None


class RoleIn(BaseModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    name: str = Field(min_length=1, max_length=60)
    permissions: list[str] = Field(max_length=len(PERMISSIONS))


class RolePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    permissions: list[str] | None = Field(default=None, max_length=len(PERMISSIONS))


class StaffIn(BaseModel):
    phone: Phone
    display_name: str = Field(min_length=1, max_length=120)
    role_key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")


class StaffPatch(BaseModel):
    role_key: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")


class PasswordIn(BaseModel):
    email: Email
    password: str = Field(min_length=10, max_length=200)


# ------------------------------------------------------------------------- tenants


@router.post("/tenants/preview")
async def preview_tenant(
    body: NeedsIn, claims: Annotated[AccessClaims, Depends(authenticated())]
) -> dict[str, Any]:
    """«جهّزنا لك نظامًا مقترحًا» before the shop exists (nothing is saved)."""
    return needs_preview(list(body.needs))


@router.post("/tenants", status_code=201)
async def create_tenant(
    body: TenantCreate,
    claims: Annotated[AccessClaims, Depends(authenticated())],
    request: Request,
    response: Response,
    db: UserDb,
) -> dict[str, Any]:
    if body.needs is not None and body.business_type != "other":
        raise AppError(
            "VALIDATION_ERROR",
            status_code=422,
            extra={"fields": {"needs": VALIDATION_MESSAGES["invalid"]}},
        )
    tenant_id = uuid7()
    default_slug = f"s-{tenant_id.hex[-12:]}"
    await db.execute(
        text("insert into tenants (id, name, business_type, slug) values (:id, :n, :b, :s)"),
        {"id": tenant_id, "n": body.name, "b": body.business_type, "s": default_slug},
    )
    # From here on the transaction acts inside the new tenant (RLS applies).
    await bind_tenant(db, tenant_id)
    role_ids: dict[str, uuid.UUID] = {}
    for key, (name, perms) in DEFAULT_ROLES.items():
        role_ids[key] = uuid7()
        await db.execute(
            text(
                "insert into roles (id, tenant_id, key, name, permissions, is_system) "
                "values (:id, :t, :k, :n, :p, true)"
            ),
            {"id": role_ids[key], "t": tenant_id, "k": key, "n": name, "p": sorted(perms)},
        )
    await db.execute(
        text("insert into memberships (id, tenant_id, user_id, role_id) values (:id, :t, :u, :r)"),
        {"id": uuid7(), "t": tenant_id, "u": claims.user_id, "r": role_ids["owner"]},
    )
    branch_id = uuid7()
    await db.execute(
        text("insert into branches (id, tenant_id, name, created_by) values (:id, :t, :n, :u)"),
        {"id": branch_id, "t": tenant_id, "n": MAIN_BRANCH, "u": claims.user_id},
    )
    needs: list[str] | None = list(body.needs) if body.needs is not None else None
    await initialize_config(db, tenant_id, body.business_type, claims.user_id, needs)
    await seed_catalog(db, tenant_id, body.business_type, claims.user_id)
    tables = int(profile(body.business_type).get("tables", 0))
    if tables:  # M10.1: dine-in types start with «طاولة 1..n»
        await seed_tables(db, tenant_id, tables)
    await audit.record(
        db,
        tenant_id=tenant_id,
        actor=claims.user_id,
        action="tenant.created",
        entity="tenant",
        entity_id=tenant_id,
        after={
            "name": body.name,
            "business_type": body.business_type,
            # M9.6: kept with the shop's history (the description is the owner's own words).
            **({"description": body.description, "needs": needs} if needs is not None else {}),
        },
    )
    access = await start_session(db, settings_of(request), response, claims.user_id, tenant_id)
    return {
        "access_token": access,
        "tenant": {"id": str(tenant_id), "name": body.name, "business_type": body.business_type},
    }


@router.get("/me")
async def me(ctx: Member) -> dict[str, Any]:
    p = ctx.principal
    row = (
        await ctx.db.execute(
            text(
                """
                select u.display_name, u.phone, u.email, t.name as tenant_name,
                       t.business_type, r.name as role_name
                from users u
                join memberships m on m.user_id = u.id and m.tenant_id = :t
                join tenants t on t.id = m.tenant_id
                join roles r on r.id = m.role_id
                where u.id = :u
                """
            ),
            {"u": p.user_id, "t": p.tenant_id},
        )
    ).one()
    mine = await ctx.db.execute(
        text(
            "select a.tenant_id, a.tenant_name, t.business_type "
            "from auth_user_memberships(:u) a join tenants t on t.id = a.tenant_id "
            "where a.tenant_status = 'active'"
        ),
        {"u": p.user_id},
    )
    names = business_types()
    fits = profile(row.business_type)
    return {
        "profile": {
            "kind": fits["kind"],
            "screens": fits["screens"],
            "ask": fits["ask"],
            "tables": bool(fits.get("tables")),  # M10.1: seats customers at tables
            "recipes": bool(fits.get("recipes")),  # M11.4: food made from ingredients
        },
        "tenants": [
            {
                "id": str(r.tenant_id),
                "name": r.tenant_name,
                "business_type": r.business_type,
                "business_type_name": names.get(r.business_type, ""),
            }
            for r in mine
        ],
        "user": {
            "id": str(p.user_id),
            "display_name": row.display_name,
            "phone": row.phone,
            "email": row.email,
        },
        "tenant": {
            "id": str(p.tenant_id),
            "name": row.tenant_name,
            "business_type": row.business_type,
            "business_type_name": names.get(row.business_type, ""),
        },
        "role": {"key": p.role_key, "name": row.role_name},
        "permissions": sorted(p.permissions),
    }


@router.put("/me/password", status_code=204)
async def set_password(
    body: PasswordIn, claims: Annotated[AccessClaims, Depends(authenticated())], db: UserDb
) -> None:
    taken = (
        await db.execute(
            text("select 1 from users where email=:e and id<>:u"),
            {"e": body.email, "u": claims.user_id},
        )
    ).first()
    if taken:
        raise AppError("EMAIL_TAKEN", status_code=409)
    await db.execute(
        text("update users set email=:e, password_hash=:h, updated_at=now() where id=:u"),
        {"e": body.email, "h": hash_password(body.password), "u": claims.user_id},
    )


# ------------------------------------------------------------------------ branches


def _branch(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "name": row.name,
        "address": row.address,
        "timezone": row.timezone,
        "active": bool(row.active),
        "opens": row.opens,
        "closes": row.closes,
    }


async def _get_branch(db: AsyncSession, branch_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text(
                "select id, name, address, timezone, active, opens, closes from branches "
                "where id=:id and deleted_at is null"
            ),
            {"id": branch_id},
        )
    ).first()
    if row is None:  # also the answer for another tenant's id: RLS hides it (PRD 8.1)
        raise AppError("NOT_FOUND", status_code=404)
    return row


@router.get("/branches")
async def list_branches(ctx: Member) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select id, name, address, timezone, active, opens, closes from branches "
            "where deleted_at is null order by created_at"
        )
    )
    return {"items": [_branch(r) for r in rows]}


@router.get("/branches/{branch_id}")
async def get_branch(branch_id: uuid.UUID, ctx: Member) -> dict[str, Any]:
    return _branch(await _get_branch(ctx.db, branch_id))


@router.post("/branches", status_code=201)
async def create_branch(
    body: BranchIn, ctx: Annotated[TenantContext, Depends(require("branches.manage"))]
) -> dict[str, Any]:
    branch_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into branches (id, tenant_id, name, address, opens, closes, created_by) "
            "values (:id, :t, :n, :a, :o, :c, :u)"
        ),
        {
            "id": branch_id,
            "t": ctx.principal.tenant_id,
            "n": body.name,
            "a": body.address,
            "o": body.opens,
            "c": body.closes,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="branch.created",
        entity="branch",
        entity_id=branch_id,
        after=body.model_dump(),
    )
    return _branch(await _get_branch(ctx.db, branch_id))


@router.patch("/branches/{branch_id}")
async def update_branch(
    branch_id: uuid.UUID,
    body: BranchPatch,
    ctx: Annotated[TenantContext, Depends(require("branches.manage"))],
) -> dict[str, Any]:
    before = _branch(await _get_branch(ctx.db, branch_id))
    changes = body.model_dump(exclude_unset=True)
    if changes.get("active") is False and before["active"]:
        others = (
            await ctx.db.execute(
                text(
                    "select count(*) from branches "
                    "where deleted_at is null and active and id <> :id"
                ),
                {"id": branch_id},
            )
        ).scalar_one()
        if not others:
            raise AppError("LAST_ACTIVE_BRANCH", status_code=422)
    if changes:
        await ctx.db.execute(
            text(
                "update branches set name=coalesce(:n, name), address=coalesce(:a, address), "
                "opens = case when :set_o then :o else opens end, "
                "closes = case when :set_c then :c else closes end, "
                "active=coalesce(:act, active), updated_at=now() where id=:id"
            ),
            {
                "n": changes.get("name"),
                "a": changes.get("address"),
                "set_o": "opens" in changes,
                "o": changes.get("opens"),
                "set_c": "closes" in changes,
                "c": changes.get("closes"),
                "act": changes.get("active"),
                "id": branch_id,
            },
        )
        await audit.record(
            ctx.db,
            tenant_id=ctx.principal.tenant_id,
            actor=ctx.principal.user_id,
            action="branch.updated",
            entity="branch",
            entity_id=branch_id,
            before=before,
            after=changes,
        )
    return _branch(await _get_branch(ctx.db, branch_id))


@router.delete("/branches/{branch_id}", status_code=204)
async def delete_branch(
    branch_id: uuid.UUID, ctx: Annotated[TenantContext, Depends(require("branches.manage"))]
) -> None:
    before = _branch(await _get_branch(ctx.db, branch_id))
    await ctx.db.execute(
        text("update branches set deleted_at=now() where id=:id"), {"id": branch_id}
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="branch.deleted",
        entity="branch",
        entity_id=branch_id,
        before=before,
    )


# --------------------------------------------------------------------------- roles


def _role(row: Any) -> dict[str, Any]:
    return {
        "key": row.key,
        "name": row.name,
        "permissions": sorted(row.permissions),
        "is_system": row.is_system,
    }


@router.get("/permissions")
async def list_permissions(
    _: Annotated[TenantContext, Depends(require("roles.manage"))],
) -> dict[str, Any]:
    return {"items": [{"key": k, "name": v} for k, v in PERMISSIONS.items()]}


@router.get("/roles")
async def list_roles(
    ctx: Annotated[TenantContext, Depends(require("roles.manage"))],
) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select key, name, permissions, is_system from roles "
            "where deleted_at is null order by is_system desc, created_at"
        )
    )
    return {"items": [_role(r) for r in rows]}


@router.post("/roles", status_code=201)
async def create_role(
    body: RoleIn, ctx: Annotated[TenantContext, Depends(require("roles.manage"))]
) -> dict[str, Any]:
    if unknown_permissions(body.permissions):
        raise AppError("UNKNOWN_PERMISSION", status_code=400)
    exists = (
        await ctx.db.execute(text("select 1 from roles where key=:k"), {"k": body.key})
    ).first()
    if exists:
        raise AppError("ROLE_EXISTS", status_code=409)
    role_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into roles (id, tenant_id, key, name, permissions, created_by) "
            "values (:id, :t, :k, :n, :p, :u)"
        ),
        {
            "id": role_id,
            "t": ctx.principal.tenant_id,
            "k": body.key,
            "n": body.name,
            "p": sorted(set(body.permissions)),
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="role.created",
        entity="role",
        entity_id=role_id,
        after=body.model_dump(),
    )
    return {
        "key": body.key,
        "name": body.name,
        "permissions": sorted(set(body.permissions)),
        "is_system": False,
    }


@router.patch("/roles/{key}")
async def update_role(
    key: str, body: RolePatch, ctx: Annotated[TenantContext, Depends(require("roles.manage"))]
) -> dict[str, Any]:
    row = (
        await ctx.db.execute(
            text(
                "select id, key, name, permissions, is_system from roles "
                "where key=:k and deleted_at is null"
            ),
            {"k": key},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row.is_system:
        raise AppError("SYSTEM_ROLE_LOCKED", status_code=400)
    if body.permissions is not None and unknown_permissions(body.permissions):
        raise AppError("UNKNOWN_PERMISSION", status_code=400)
    perms = sorted(set(body.permissions)) if body.permissions is not None else None
    await ctx.db.execute(
        text(
            "update roles set name=coalesce(:n, name), permissions=coalesce(:p, permissions), "
            "updated_at=now() where id=:id"
        ),
        {"n": body.name, "p": perms, "id": row.id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="role.updated",
        entity="role",
        entity_id=row.id,
        before=_role(row),
        after=body.model_dump(exclude_unset=True),
    )
    updated = (
        await ctx.db.execute(
            text("select key, name, permissions, is_system from roles where id=:id"), {"id": row.id}
        )
    ).one()
    return _role(updated)


# --------------------------------------------------------------------------- staff


async def _role_id(db: AsyncSession, key: str) -> uuid.UUID:
    role_id = (
        await db.execute(
            text("select id from roles where key=:k and deleted_at is null"), {"k": key}
        )
    ).scalar()
    if role_id is None:
        raise AppError("NOT_FOUND", status_code=404)
    return uuid.UUID(str(role_id))


@router.post("/staff", status_code=201)
async def add_staff(
    body: StaffIn, ctx: Annotated[TenantContext, Depends(require("staff.manage"))]
) -> dict[str, Any]:
    role_id = await _role_id(ctx.db, body.role_key)
    user_id = (
        await ctx.db.execute(text("select id from users where phone=:p"), {"p": body.phone})
    ).scalar()
    if user_id is None:
        user_id = uuid7()
        await ctx.db.execute(
            text("insert into users (id, phone, display_name) values (:id, :p, :n)"),
            {"id": user_id, "p": body.phone, "n": body.display_name},
        )
    exists = (
        await ctx.db.execute(text("select 1 from memberships where user_id=:u"), {"u": user_id})
    ).first()
    if exists:
        raise AppError("STAFF_EXISTS", status_code=409)
    await ctx.db.execute(
        text(
            "insert into memberships (id, tenant_id, user_id, role_id, created_by) "
            "values (:id, :t, :u, :r, :by)"
        ),
        {
            "id": uuid7(),
            "t": ctx.principal.tenant_id,
            "u": user_id,
            "r": role_id,
            "by": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="staff.added",
        entity="user",
        entity_id=uuid.UUID(str(user_id)),
        after={"display_name": body.display_name, "role": body.role_key},
    )
    return {"user_id": str(user_id), "role_key": body.role_key}


@router.patch("/staff/{user_id}")
async def change_staff_role(
    user_id: uuid.UUID,
    body: StaffPatch,
    ctx: Annotated[TenantContext, Depends(require("staff.manage"))],
) -> dict[str, Any]:
    current = (
        await ctx.db.execute(
            text(
                "select m.id, r.key from memberships m join roles r on r.id=m.role_id "
                "where m.user_id=:u and m.deleted_at is null"
            ),
            {"u": user_id},
        )
    ).first()
    if current is None:
        raise AppError("NOT_FOUND", status_code=404)
    if current.key == "owner" and body.role_key != "owner":
        owners = (
            await ctx.db.execute(
                text(
                    "select count(*) from memberships m join roles r on r.id=m.role_id "
                    "where r.key='owner' and m.deleted_at is null and m.status='active'"
                )
            )
        ).scalar_one()
        if owners <= 1:
            raise AppError("LAST_OWNER", status_code=400)
    role_id = await _role_id(ctx.db, body.role_key)
    await ctx.db.execute(
        text("update memberships set role_id=:r, updated_at=now() where id=:id"),
        {"r": role_id, "id": current.id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="staff.role_changed",
        entity="user",
        entity_id=user_id,
        before={"role": current.key},
        after={"role": body.role_key},
    )
    return {"user_id": str(user_id), "role_key": body.role_key}


# ----------------------------------------------------------------------- audit log


@router.get("/audit-log")
async def audit_log(
    ctx: Annotated[TenantContext, Depends(require("audit.view"))],
) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select id, at, actor_user_id, source, action, entity, entity_id "
            "from audit_log order by at desc, id desc limit 100"
        )
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "at": r.at.isoformat(),
                "actor": str(r.actor_user_id or ""),
                "source": r.source,
                "action": r.action,
                "entity": r.entity,
                "entity_id": str(r.entity_id or ""),
            }
            for r in rows
        ]
    }
