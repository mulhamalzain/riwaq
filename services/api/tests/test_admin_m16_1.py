"""M16.1: platform_admin permission, mandatory TOTP 2FA, and Path 23 tenant suspension."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import CSRF, FakeSms, new_phone, signup_tenant


async def _otp_login(client: AsyncClient, sms: FakeSms, phone: str) -> tuple[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    code = sms.last_code(phone)
    res = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code})
    assert res.status_code == 200
    body = res.json()
    return body["access_token"], body["user"]["id"]


@pytest.mark.asyncio
async def test_non_admin_rejected_and_2fa_required_for_admin(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    user_token, user_id = await _otp_login(client, sms, new_phone())
    r_user = await client.get(
        "/api/v1/admin/tenants",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert r_user.status_code == 403

    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update users set is_platform_admin = true where id = :id"),
            {"id": user_id},
        )

    # Without TOTP 2FA verified, still 403
    r_no_2fa = await client.get(
        "/api/v1/admin/tenants",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert r_no_2fa.status_code == 403


@pytest.mark.asyncio
async def test_admin_2fa_and_path_23_suspend_reactivate(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    from app.core.totp import totp_code

    merchant = await signup_tenant(client, "مقهى التجربة", "cafe")
    admin_token, admin_id = await _otp_login(client, sms, new_phone())
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update users set is_platform_admin = true where id = :id"),
            {"id": admin_id},
        )

    setup_res = await client.post(
        "/api/v1/admin/2fa/setup",
        headers={"Authorization": f"Bearer {admin_token}", **CSRF},
    )
    assert setup_res.status_code == 200
    secret = setup_res.json()["secret"]

    verify_res = await client.post(
        "/api/v1/admin/2fa/verify",
        headers={"Authorization": f"Bearer {admin_token}", **CSRF},
        json={"code": totp_code(secret)},
    )
    assert verify_res.status_code == 200
    admin_2fa_token = verify_res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_2fa_token}", **CSRF}

    lst = await client.get("/api/v1/admin/tenants", headers=admin_headers)
    assert lst.status_code == 200
    assert any(t["id"] == merchant.tenant_id for t in lst.json()["items"])

    # Path 23: Suspend tenant
    susp = await client.post(
        f"/api/v1/admin/tenants/{merchant.tenant_id}/suspend",
        headers=admin_headers,
        json={"reason": "انتهاء فترة الاشتراك التجريبي"},
    )
    assert susp.status_code == 200
    assert susp.json()["status"] == "suspended"

    # Merchant cannot access /me while suspended
    me_blocked = await client.get("/api/v1/me", headers=merchant.auth)
    assert me_blocked.status_code == 403

    # Reactivate tenant
    react = await client.post(
        f"/api/v1/admin/tenants/{merchant.tenant_id}/reactivate",
        headers=admin_headers,
    )
    assert react.status_code == 200
    assert react.json()["status"] == "active"

    me_ok = await client.get("/api/v1/me", headers=merchant.auth)
    assert me_ok.status_code == 200
