"""Tenant context: every tenant-scoped unit of work runs in one transaction with
app.tenant_id set LOCAL to that transaction (PRD 8.1)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession


@asynccontextmanager
async def tenant_connection(
    engine: AsyncEngine, tenant_id: uuid.UUID
) -> AsyncIterator[AsyncConnection]:
    async with engine.begin() as conn:
        # set_config(..., is_local => true) is SET LOCAL with a bind parameter.
        await conn.execute(
            text("select set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)}
        )
        yield conn


async def bind_tenant(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Call at the start of a session transaction before touching tenant tables."""
    await session.execute(
        text("select set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)}
    )
