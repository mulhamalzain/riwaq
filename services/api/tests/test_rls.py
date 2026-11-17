"""Tenant isolation at the database layer (PRD 8.1). These run against real Postgres."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.ids import uuid7
from app.db.schema import PLATFORM_TABLES
from app.db.tenancy import tenant_connection

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def _make_tenant(owner_engine: AsyncEngine, name: str) -> uuid.UUID:
    tid = uuid7()
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("insert into tenants (id, name, business_type) values (:id, :n, 'cafe')"),
            {"id": tid, "n": name},
        )
    return tid


async def test_app_role_cannot_bypass_rls(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn:
        row = (
            await conn.execute(
                text("select rolsuper, rolbypassrls from pg_roles where rolname = current_user")
            )
        ).one()
        owned = (
            await conn.execute(
                text(
                    "select count(*) from pg_tables "
                    "where schemaname='public' and tableowner=current_user"
                )
            )
        ).scalar_one()
    assert row == (False, False)
    assert owned == 0


async def test_every_tenant_table_has_forced_rls(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    """
                    select c.relname,
                           c.relrowsecurity, c.relforcerowsecurity,
                           exists (select 1 from information_schema.columns col
                                   where col.table_schema='public' and col.table_name=c.relname
                                     and col.column_name='tenant_id') as has_tenant,
                           (select count(*) from pg_policies p
                             where p.schemaname='public' and p.tablename=c.relname) as policies
                    from pg_class c join pg_namespace n on n.oid=c.relnamespace
                    where n.nspname='public' and c.relkind='r' and c.relname <> 'alembic_version'
                    """
                )
            )
        ).all()
    tenant_tables = [r for r in rows if r.relname not in PLATFORM_TABLES]
    assert tenant_tables, "expected tenant tables"
    bad = [
        r.relname
        for r in tenant_tables
        if not (r.relrowsecurity and r.relforcerowsecurity and r.has_tenant and r.policies >= 1)
    ]
    assert bad == []


async def test_tenant_cannot_see_or_change_another_tenants_rows(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    a = await _make_tenant(owner_engine, "محل أ")
    b = await _make_tenant(owner_engine, "محل ب")
    branch_id = uuid7()

    async with tenant_connection(app_engine, a) as conn:
        await conn.execute(
            text("insert into branches (id, tenant_id, name) values (:id, :t, 'الفرع الرئيسي')"),
            {"id": branch_id, "t": a},
        )

    async with tenant_connection(app_engine, b) as conn:
        seen = (
            await conn.execute(
                text("select count(*) from branches where id=:id"), {"id": branch_id}
            )
        ).scalar_one()
        updated = (
            await conn.execute(
                text("update branches set name='اختراق' where id=:id"), {"id": branch_id}
            )
        ).rowcount
        deleted = (
            await conn.execute(text("delete from branches where id=:id"), {"id": branch_id})
        ).rowcount
    assert (seen, updated, deleted) == (0, 0, 0)

    async with tenant_connection(app_engine, a) as conn:
        name = (
            await conn.execute(text("select name from branches where id=:id"), {"id": branch_id})
        ).scalar_one()
    assert name == "الفرع الرئيسي"


async def test_no_tenant_context_sees_nothing(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    a = await _make_tenant(owner_engine, "محل ج")
    async with tenant_connection(app_engine, a) as conn:
        await conn.execute(
            text("insert into branches (id, tenant_id, name) values (:id, :t, 'فرع')"),
            {"id": uuid7(), "t": a},
        )
    async with app_engine.connect() as conn:
        count = (await conn.execute(text("select count(*) from branches"))).scalar_one()
    assert count == 0


async def test_cannot_write_rows_for_another_tenant(
    owner_engine: AsyncEngine, app_engine: AsyncEngine
) -> None:
    a = await _make_tenant(owner_engine, "محل د")
    b = await _make_tenant(owner_engine, "محل هـ")
    with pytest.raises(DBAPIError, match="row-level security"):
        async with tenant_connection(app_engine, a) as conn:
            await conn.execute(
                text("insert into branches (id, tenant_id, name) values (:id, :t, 'دخيل')"),
                {"id": uuid7(), "t": b},
            )


async def test_audit_log_is_append_only(owner_engine: AsyncEngine, app_engine: AsyncEngine) -> None:
    a = await _make_tenant(owner_engine, "محل و")
    entry = uuid7()
    async with tenant_connection(app_engine, a) as conn:
        await conn.execute(
            text(
                "insert into audit_log (id, tenant_id, source, action, entity) "
                "values (:id, :t, 'system', 'tenant.created', 'tenant')"
            ),
            {"id": entry, "t": a},
        )
    for stmt in (
        "update audit_log set action='x' where id=:id",
        "delete from audit_log where id=:id",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with tenant_connection(app_engine, a) as conn:
                await conn.execute(text(stmt), {"id": entry})
