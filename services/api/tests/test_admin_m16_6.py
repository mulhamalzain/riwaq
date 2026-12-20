"""M16.6: Platform announcements (targeted by plan) & platform_admin template editor."""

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
async def test_announcements_and_templates_admin_only(
    client: AsyncClient,
    sms: FakeSms,
    owner_engine: AsyncEngine,
) -> None:
    t_start = await signup_tenant(client, "مقهى البداية", "cafe")

    # Non-admin rejected with 403
    assert (
        await client.post(
            "/api/v1/admin/announcements",
            headers={**t_start.auth, **CSRF},
            json={"title": "تحديث", "body": "تفصيل", "kind": "info", "target_plan": "all"},
        )
    ).status_code == 403
    assert (
        await client.patch(
            "/api/v1/admin/templates/cafe",
            headers={**t_start.auth, **CSRF},
            json={"name": "مقهى محدّث", "description": "وصف"},
        )
    ).status_code == 403

    admin_h = await _admin_headers(client, sms, owner_engine)

    # Create announcement targeting 'all' and another targeting 'growth'
    a1 = await client.post(
        "/api/v1/admin/announcements",
        headers=admin_h,
        json={
            "title": "تحديث جديد",
            "body": "تم تحسين السرعة",
            "kind": "update",
            "target_plan": "all",
        },
    )
    assert a1.status_code == 201
    a2 = await client.post(
        "/api/v1/admin/announcements",
        headers=admin_h,
        json={
            "title": "ميزة للنمو",
            "body": "خاص بباقة النمو",
            "kind": "info",
            "target_plan": "growth",
        },
    )
    assert a2.status_code == 201

    # Start-plan tenant sees 'all' announcement, not 'growth'-only
    feed = await client.get("/api/v1/support/announcements", headers=t_start.auth)
    assert feed.status_code == 200
    titles = {x["title"] for x in feed.json()["items"]}
    assert "تحديث جديد" in titles
    assert "ميزة للنمو" not in titles

    # Admin templates list & update
    tpls = await client.get("/api/v1/admin/templates", headers=admin_h)
    assert tpls.status_code == 200
    assert any(x["key"] == "cafe" for x in tpls.json()["items"])

    upd = await client.patch(
        "/api/v1/admin/templates/cafe",
        headers=admin_h,
        json={"name": "مقهى وكافيه", "description": "قالب محدث"},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "مقهى وكافيه"
