"""Auth, tenant signup, permissions and HTTP-level isolation (PRD 8, 16, 18.2 #16/#17/#23)."""

from __future__ import annotations

import secrets

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import (
    CSRF,
    FakeSms,
    login_with_otp,
    new_phone,
    signup_tenant,
)

pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_otp_login_creates_user_and_returns_access_token(
    client: AsyncClient, sms: FakeSms
) -> None:
    phone = new_phone()
    res = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    assert res.status_code == 204
    code = sms.last_code(phone)
    res = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code})
    assert res.status_code == 200
    body = res.json()
    assert body["access_token"]
    assert body["memberships"] == []
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" in cookie


async def test_wrong_otp_is_rejected_in_arabic(client: AsyncClient, sms: FakeSms) -> None:
    phone = new_phone()
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    res = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"})
    assert res.status_code == 400
    assert res.json() == {"code": "INVALID_OTP", "message": "رمز التحقق غير صحيح."}


async def test_otp_requests_are_rate_limited(client: AsyncClient) -> None:
    phone = new_phone()
    statuses = [
        (await client.post("/api/v1/auth/otp/request", json={"phone": phone})).status_code
        for _ in range(4)
    ]
    assert statuses == [204, 204, 204, 429]


async def test_bad_phone_format_is_arabic(client: AsyncClient) -> None:
    res = await client.post("/api/v1/auth/otp/request", json={"phone": "12345"})
    assert res.status_code == 422
    assert res.json()["fields"]["phone"] == "صيغة رقم الجوال غير صحيحة. مثال: 05xxxxxxxx"


async def test_signup_tenant_gives_owner_role_branch_and_audit(client: AsyncClient) -> None:
    session = await signup_tenant(client, name="مقهى الرواق", business_type="cafe")
    me = (await client.get("/api/v1/me", headers=session.auth)).json()
    assert me["tenant"]["name"] == "مقهى الرواق"
    assert me["role"]["key"] == "owner"
    assert "builder.publish" in me["permissions"]
    branches = (await client.get("/api/v1/branches", headers=session.auth)).json()
    assert [b["name"] for b in branches["items"]] == ["الفرع الرئيسي"]
    log = (await client.get("/api/v1/audit-log", headers=session.auth)).json()
    assert log["items"][0]["action"] == "tenant.created"


async def test_access_token_required(client: AsyncClient) -> None:
    res = await client.get("/api/v1/me")
    assert res.status_code == 401
    assert res.json()["message"] == "انتهت الجلسة. سجّل الدخول مرة أخرى."


async def test_other_tenant_resources_are_not_found(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="محل أ")
    b = await signup_tenant(client, name="محل ب")
    a_branch = (await client.get("/api/v1/branches", headers=a.auth)).json()["items"][0]["id"]
    for method, body in (("GET", None), ("PATCH", {"name": "اختراق"}), ("DELETE", None)):
        res = await client.request(
            method, f"/api/v1/branches/{a_branch}", json=body, headers=b.auth
        )
        assert res.status_code == 404, method
        assert res.json() == {"code": "NOT_FOUND", "message": "غير موجود."}
    still = await client.get(f"/api/v1/branches/{a_branch}", headers=a.auth)
    assert still.json()["name"] == "الفرع الرئيسي"


async def test_cannot_select_a_tenant_you_do_not_belong_to(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="محل ج")
    b = await signup_tenant(client, name="محل د")
    res = await client.post(
        "/api/v1/auth/select-tenant", json={"tenant_id": a.tenant_id}, headers=b.auth
    )
    assert res.status_code == 404


async def test_cashier_cannot_manage_branches_or_roles(
    client: AsyncClient, sms: FakeSms, owner_engine: AsyncEngine
) -> None:
    owner = await signup_tenant(client, name="محل هـ")
    cashier_phone = new_phone()
    res = await client.post(
        "/api/v1/staff",
        json={"phone": cashier_phone, "display_name": "سارة", "role_key": "cashier"},
        headers=owner.auth,
    )
    assert res.status_code == 201
    cashier = await login_with_otp(client, sms, cashier_phone)
    res = await client.post(
        "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=cashier.auth
    )
    assert res.status_code == 200
    cashier_auth = {"Authorization": f"Bearer {res.json()['access_token']}"}
    for method, path, body in (
        ("POST", "/api/v1/branches", {"name": "فرع"}),
        ("POST", "/api/v1/roles", {"key": "x", "name": "دور", "permissions": []}),
        ("GET", "/api/v1/audit-log", None),
    ):
        res = await client.request(method, path, json=body, headers=cashier_auth)
        assert res.status_code == 403, path
        assert res.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."


async def test_permission_change_applies_immediately(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, name="محل و")
    phone = new_phone()
    await client.post(
        "/api/v1/staff",
        json={"phone": phone, "display_name": "خالد", "role_key": "cashier"},
        headers=owner.auth,
    )
    staff = await login_with_otp(client, sms, phone)
    token = (
        await client.post(
            "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=staff.auth
        )
    ).json()["access_token"]
    staff_auth = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/audit-log", headers=staff_auth)).status_code == 403
    res = await client.post(
        "/api/v1/roles",
        json={"key": "supervisor", "name": "مشرف", "permissions": ["reports.view", "audit.view"]},
        headers=owner.auth,
    )
    assert res.status_code == 201
    res = await client.patch(
        f"/api/v1/staff/{staff.user_id}", json={"role_key": "supervisor"}, headers=owner.auth
    )
    assert res.status_code == 200
    assert (await client.get("/api/v1/audit-log", headers=staff_auth)).status_code == 200


async def test_unknown_permission_is_rejected(client: AsyncClient) -> None:
    owner = await signup_tenant(client, name="محل ز")
    res = await client.post(
        "/api/v1/roles",
        json={"key": "odd", "name": "غريب", "permissions": ["root.everything"]},
        headers=owner.auth,
    )
    assert res.status_code == 400
    assert res.json()["code"] == "UNKNOWN_PERMISSION"


async def test_system_roles_cannot_be_changed(client: AsyncClient) -> None:
    owner = await signup_tenant(client, name="محل ح")
    res = await client.patch("/api/v1/roles/owner", json={"permissions": []}, headers=owner.auth)
    assert res.status_code == 400
    assert res.json()["code"] == "SYSTEM_ROLE_LOCKED"


async def test_refresh_rotates_and_reuse_revokes_family(client: AsyncClient, sms: FakeSms) -> None:
    session = await login_with_otp(client, sms, new_phone())
    first = session.refresh_cookie
    res = await client.post("/api/v1/auth/refresh", cookies={"riwaq_refresh": first}, headers=CSRF)
    assert res.status_code == 200
    second = res.cookies.get("riwaq_refresh")
    assert second and second != first
    reuse = await client.post(
        "/api/v1/auth/refresh", cookies={"riwaq_refresh": first}, headers=CSRF
    )
    assert reuse.status_code == 401
    after = await client.post(
        "/api/v1/auth/refresh", cookies={"riwaq_refresh": second}, headers=CSRF
    )
    assert after.status_code == 401, "reuse of an old token must revoke the whole family"


async def test_refresh_requires_csrf_header(client: AsyncClient, sms: FakeSms) -> None:
    session = await login_with_otp(client, sms, new_phone())
    res = await client.post(
        "/api/v1/auth/refresh", cookies={"riwaq_refresh": session.refresh_cookie}
    )
    assert res.status_code == 403
    assert res.json()["code"] == "CSRF_FAILED"


async def test_password_login_and_lockout(client: AsyncClient) -> None:
    owner = await signup_tenant(client, name="محل ط")
    password = secrets.token_urlsafe(16)  # generated: no literal secrets in the repo
    res = await client.put(
        "/api/v1/me/password",
        json={"email": "owner.t@example.com", "password": password},
        headers=owner.auth,
    )
    assert res.status_code == 204
    ok = await client.post(
        "/api/v1/auth/password/login",
        json={"email": "owner.t@example.com", "password": password},
    )
    assert ok.status_code == 200
    statuses = [
        (
            await client.post(
                "/api/v1/auth/password/login",
                json={"email": "owner.t@example.com", "password": "wrong-password"},
            )
        ).status_code
        for _ in range(6)
    ]
    assert statuses[:4] == [401, 401, 401, 401]
    assert statuses[-1] == 429


async def test_suspended_tenant_cannot_be_used(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    owner = await signup_tenant(client, name="محل ي")
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update tenants set status='suspended' where id=:t"), {"t": owner.tenant_id}
        )
    res = await client.get("/api/v1/me", headers=owner.auth)
    assert res.status_code == 403
    assert res.json() == {
        "code": "TENANT_SUSPENDED",
        "message": "تم إيقاف حساب هذا النشاط. تواصل مع الدعم.",
    }


async def test_logout_all_revokes_every_refresh_token(client: AsyncClient, sms: FakeSms) -> None:
    phone = new_phone()
    s1 = await login_with_otp(client, sms, phone)
    s2 = await login_with_otp(client, sms, phone)
    res = await client.post("/api/v1/auth/logout-all", headers={**s1.auth, **CSRF})
    assert res.status_code == 204
    for cookie in (s1.refresh_cookie, s2.refresh_cookie):
        res = await client.post(
            "/api/v1/auth/refresh", cookies={"riwaq_refresh": cookie}, headers=CSRF
        )
        assert res.status_code == 401
