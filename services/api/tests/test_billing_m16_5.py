"""M16.5: Plan proration in halalas, 1-click cancel, and 7-day grace period -> read_only mode."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_proration_and_one_click_cancel(client: AsyncClient) -> None:
    t1 = await signup_tenant(client, "مقهى الترقية", "cafe")
    h1 = {**t1.auth, **CSRF}

    # Activate start plan first (14900 halalas, 30 days)
    pay = await client.post(
        "/api/v1/billing/pay",
        headers=h1,
        json={"plan_key": "start", "cycle": "monthly", "branches_count": 1},
    )
    assert pay.status_code == 201

    # Preview upgrade to growth (29900 halalas)
    prev = await client.get(
        "/api/v1/billing/proration-preview?plan_key=growth&cycle=monthly&branches_count=1",
        headers=t1.auth,
    )
    assert prev.status_code == 200
    delta = prev.json()["delta_halalas"]
    assert 0 < delta <= 15000

    # Apply upgrade
    chg = await client.post(
        "/api/v1/billing/change-plan",
        headers=h1,
        json={"plan_key": "growth", "cycle": "monthly", "branches_count": 1},
    )
    assert chg.status_code == 200
    assert chg.json()["plan_key"] == "growth"

    # 1-click cancel with optional reason (empty or text allowed)
    can = await client.post(
        "/api/v1/billing/cancel",
        headers=h1,
        json={"reason": "إغلاق مؤقت"},
    )
    assert can.status_code == 200
    assert can.json()["status"] == "canceled"


@pytest.mark.asyncio
async def test_grace_period_expired_enforces_read_only_but_allows_exports_and_billing(
    client: AsyncClient,
    owner_engine: AsyncEngine,
) -> None:
    t1 = await signup_tenant(client, "متجر السماح", "cafe")
    h1 = {**t1.auth, **CSRF}

    # Simulate past_due with expired 7-day grace_until
    await client.get("/api/v1/billing/subscription", headers=t1.auth)
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                """
                update tenant_subscriptions
                set status = 'past_due', grace_until = now() - interval '1 hour'
                where tenant_id = :tid
                """
            ),
            {"tid": t1.tenant_id},
        )

    # Trigger grace check -> transitions to read_only
    sub = await client.get("/api/v1/billing/subscription", headers=t1.auth)
    assert sub.status_code == 200
    assert sub.json()["subscription"]["status"] == "read_only"

    # Mutations (e.g. creating product) are blocked with 403
    prod = await client.post(
        "/api/v1/products",
        headers=h1,
        json={"name": "قهوة", "price": 1500, "tax_bp": 1500, "available": True},
    )
    assert prod.status_code == 403

    # Reads & full data exports remain 200
    exp = await client.get("/api/v1/products/export", headers=t1.auth)
    assert exp.status_code == 200

    # Renewing via billing/pay restores active status
    pay = await client.post(
        "/api/v1/billing/pay",
        headers=h1,
        json={"plan_key": "start", "cycle": "monthly", "branches_count": 1},
    )
    assert pay.status_code == 201
    prod_ok = await client.post(
        "/api/v1/products",
        headers=h1,
        json={"name": "قهوة", "price": 1500, "tax_bp": 1500, "available": True},
    )
    assert prod_ok.status_code == 201
