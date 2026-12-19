"""M16.3: Admin overview (AI usage/cost, live health, ZATCA summary) & read-only impersonation."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import CSRF, FakeSms, new_phone, signup_tenant


async def _admin_headers(
    client: AsyncClient, sms: FakeSms, owner_engine: AsyncEngine
) -> dict[str, str]:
    from app.core.totp import totp_code

    phone = new_phone()
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    res = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": sms.last_code(phone)}
    )
    body = res.json()
    token = body["access_token"]
    uid = body["user"]["id"]
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update users set is_platform_admin = true where id = :id"),
            {"id": uid},
        )
    s = await client.post(
        "/api/v1/admin/2fa/setup",
        headers={"Authorization": f"Bearer {token}", **CSRF},
    )
    v = await client.post(
        "/api/v1/admin/2fa/verify",
        headers={"Authorization": f"Bearer {token}", **CSRF},
        json={"code": totp_code(s.json()["secret"])},
    )
    return {"Authorization": f"Bearer {v.json()['access_token']}", **CSRF}


@pytest.mark.asyncio
async def test_admin_overview_and_readonly_impersonation(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    merchant = await signup_tenant(client, "مخبز الواحة", "bakery")

    # Non-admin rejected
    r_denied = await client.get("/api/v1/admin/overview", headers=merchant.auth)
    assert r_denied.status_code == 403

    admin_h = await _admin_headers(client, sms, owner_engine)
    ov = await client.get("/api/v1/admin/overview", headers=admin_h)
    assert ov.status_code == 200
    body = ov.json()
    assert body["health"]["database"] == "operational"
    assert "zatca" in body["health"]
    assert any(u["tenant_id"] == merchant.tenant_id for u in body["ai_usage"])

    # Impersonate without owner consent fails
    no_consent = await client.post(
        f"/api/v1/admin/tenants/{merchant.tenant_id}/impersonate",
        headers=admin_h,
        json={"owner_consent": False, "reason": "فحص مشكلة"},
    )
    assert no_consent.status_code == 400

    # Impersonate with owner consent succeeds read-only and logs to audit_log
    imp = await client.post(
        f"/api/v1/admin/tenants/{merchant.tenant_id}/impersonate",
        headers=admin_h,
        json={"owner_consent": True, "reason": "مراجعة إعدادات المتجر"},
    )
    assert imp.status_code == 200
    imp_body = imp.json()
    assert imp_body["read_only"] is True
    assert imp_body["tenant"]["id"] == merchant.tenant_id

    audit = await client.get("/api/v1/audit-log", headers=merchant.auth)
    assert audit.status_code == 200
    assert any(a["action"] == "admin.impersonate.start" for a in audit.json()["items"])
