"""M16.2: Dynamic plans, contact leads management, support tickets & feature requests (RLS)."""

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
async def test_dynamic_plans_and_admin_update(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    pub = await client.get("/api/v1/public/plans")
    assert pub.status_code == 200
    keys = {p["key"]: p for p in pub.json()["items"]}
    assert "start" in keys and "growth" in keys

    admin_h = await _admin_headers(client, sms, owner_engine)
    upd = await client.patch(
        "/api/v1/admin/plans/start",
        headers=admin_h,
        json={"monthly_halalas": 16900, "annual_halalas": 169000, "extra_branch_halalas": 5500},
    )
    assert upd.status_code == 200
    assert upd.json()["monthly_halalas"] == 16900

    pub2 = await client.get("/api/v1/public/plans")
    keys2 = {p["key"]: p for p in pub2.json()["items"]}
    assert keys2["start"]["monthly_halalas"] == 16900


@pytest.mark.asyncio
async def test_leads_support_tickets_and_feature_requests_rls(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    # Create a public contact lead
    lead_res = await client.post(
        "/api/v1/public/contact",
        json={
            "name": "أحمد",
            "phone": "0501234567",
            "business_name": "مقهى النخيل",
            "business_type": "cafe",
            "website": "",
        },
    )
    assert lead_res.status_code == 201

    t1 = await signup_tenant(client, "متجر أول", "cafe")
    t2 = await signup_tenant(client, "متجر ثان", "cafe")

    # Merchant opens support ticket + feature request
    tk = await client.post(
        "/api/v1/support/tickets",
        headers={**t1.auth, **CSRF},
        json={
            "subject": "مشكلة طباعة",
            "details": "الطابعة لا تستجيب",
            "diagnostics": {"os": "win"},
        },
    )
    assert tk.status_code == 201
    tk_id = tk.json()["id"]

    # Tenant 2 cannot see Tenant 1's tickets
    t2_list = await client.get("/api/v1/support/tickets", headers=t2.auth)
    assert t2_list.status_code == 200
    assert all(x["id"] != tk_id for x in t2_list.json()["items"])

    fr = await client.post(
        "/api/v1/support/feature-requests",
        headers={**t1.auth, **CSRF},
        json={"title": "تقرير شهري تلقائي", "source": "merchant"},
    )
    assert fr.status_code == 201

    admin_h = await _admin_headers(client, sms, owner_engine)
    leads = await client.get("/api/v1/admin/leads", headers=admin_h)
    assert leads.status_code == 200
    lead_id = leads.json()["items"][0]["id"]

    l_upd = await client.patch(
        f"/api/v1/admin/leads/{lead_id}",
        headers=admin_h,
        json={"status": "contacted", "notes": "تم الاتصال"},
    )
    assert l_upd.status_code == 200
    assert l_upd.json()["status"] == "contacted"

    tickets = await client.get("/api/v1/admin/support/tickets", headers=admin_h)
    assert tickets.status_code == 200
    assert any(x["id"] == tk_id for x in tickets.json()["items"])

    t_upd = await client.patch(
        f"/api/v1/admin/support/tickets/{t1.tenant_id}/{tk_id}",
        headers=admin_h,
        json={"status": "resolved", "admin_reply": "تم الحل"},
    )
    assert t_upd.status_code == 200
    assert t_upd.json()["status"] == "resolved"
