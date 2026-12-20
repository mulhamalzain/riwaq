"""M18.1: Security & bug-hunter regression tests (TDD)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_security_headers_present_on_api_responses(client: AsyncClient) -> None:
    res = await client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_prod_env_disables_openapi_docs(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.main import create_app

    monkeypatch.setenv("ENV", "prod")
    prod_app = create_app()
    assert prod_app.docs_url is None
    assert prod_app.openapi_url is None


@pytest.mark.asyncio
async def test_public_quote_rejects_suspended_or_read_only_tenant(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    t = await signup_tenant(client, "مقهى العروض", "cafe")
    h = {**t.auth, **CSRF}

    q_res = await client.post(
        "/api/v1/quotes",
        headers=h,
        json={
            "customer_name": "عميل",
            "valid_until": (datetime.now(UTC) + timedelta(days=7)).date().isoformat(),
            "items": [
                {"name": "قهوة", "qty_milli": 1000, "unit_price_halalas": 1500, "tax_bp": 1500}
            ],
        },
    )
    assert q_res.status_code == 201
    token = q_res.json()["public_token"]

    async with AsyncSession(owner_engine) as db:
        await db.execute(
            text("update tenants set status = 'suspended' where id = :tid"),
            {"tid": UUID(t.tenant_id)},
        )
        await db.commit()

    pub_get = await client.get(f"/api/v1/public/q/{token}")
    assert pub_get.status_code == 404

    pub_resp = await client.post(
        f"/api/v1/public/q/{token}/respond",
        json={"decision": "accept"},
    )
    assert pub_resp.status_code == 404


@pytest.mark.asyncio
async def test_expired_past_due_grace_enforces_read_only_immediately(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    t = await signup_tenant(client, "مقهى السماح", "cafe")
    h = {**t.auth, **CSRF}

    sub = await client.get("/api/v1/billing/subscription", headers=h)
    assert sub.status_code == 200

    async with AsyncSession(owner_engine) as db:
        await db.execute(
            text(
                "update tenant_subscriptions set status = 'past_due', "
                "grace_until = now() - interval '1 hour' where tenant_id = :tid"
            ),
            {"tid": UUID(t.tenant_id)},
        )
        await db.commit()

    mut = await client.post(
        "/api/v1/devices",
        headers=h,
        json={"name": "طابعة", "kind": "receipt_printer", "connection_type": "fake"},
    )
    assert mut.status_code == 403
