"""M13.1 (PRD 13.7, 13.18): merchant storefront settings, table QR codes, and the public menu
read API with RLS tenant isolation, HTML sanitization, operating hours, and permission checks."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_storefront_settings_qr_and_permissions(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مطعم الرواق", "restaurant")
    headers = {**owner.auth, **CSRF}

    res = await client.get("/api/v1/storefront/settings", headers=headers)
    assert res.status_code == 200, res.text
    initial = res.json()
    assert initial["slug"].startswith("s-")
    assert initial["enabled"] is True
    assert initial["eastern_digits"] is False
    assert "<svg" in initial["qr_svg"]
    # A restaurant starts with 6 seeded tables, each with its own QR SVG.
    assert len(initial["tables"]) == 6
    assert all("<svg" in t["qr_svg"] and t["name"] for t in initial["tables"])

    # Update slug, hours, cutoff, eastern digits, and welcome note.
    upd = await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "riwaq-grill",
            "enabled": True,
            "opens": "08:00",
            "closes": "23:00",
            "cutoff_minutes": 15,
            "eastern_digits": True,
            "welcome_note": "أهلًا بكم <b>في مطعمنا</b>",
        },
    )
    assert upd.status_code == 200, upd.text
    saved = upd.json()
    assert saved["slug"] == "riwaq-grill"
    assert saved["eastern_digits"] is True
    assert saved["cutoff_minutes"] == 15
    assert "<b>" not in saved["welcome_note"]
    assert "أهلًا بكم في مطعمنا" in saved["welcome_note"]

    # Another tenant cannot claim the same slug.
    other = await signup_tenant(client, "مقهى آخر", "cafe")
    dup = await client.put(
        "/api/v1/storefront/settings",
        headers={**other.auth, **CSRF},
        json={
            "slug": "riwaq-grill",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["message"] == "هذا الرابط مستخدم لمحل آخر. اختر رابطًا مختلفًا."

    # A cashier can read settings (member) but cannot modify them (403).
    cashier_phone = new_phone()
    add = await client.post(
        "/api/v1/staff",
        headers=headers,
        json={"phone": cashier_phone, "display_name": "كاشير", "role_key": "cashier"},
    )
    assert add.status_code == 201
    cashier = await login_with_otp(client, client._riwaq_sms, cashier_phone)  # type: ignore[attr-defined]
    enter = await client.post(
        "/api/v1/auth/select-tenant",
        headers={**cashier.auth, **CSRF},
        json={"tenant_id": owner.tenant_id},
    )
    assert enter.status_code == 200
    cashier_headers = {"Authorization": f"Bearer {enter.json()['access_token']}", **CSRF}
    can_read = await client.get("/api/v1/storefront/settings", headers=cashier_headers)
    assert can_read.status_code == 200
    forbidden = await client.put(
        "/api/v1/storefront/settings",
        headers=cashier_headers,
        json={
            "slug": "hacked-slug",
            "enabled": False,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )
    assert forbidden.status_code == 403


@pytest.mark.asyncio
async def test_public_menu_isolation_sanitization_and_visibility(client: AsyncClient) -> None:
    shop_a = await signup_tenant(client, "مقهى النور <script>x</script>", "cafe")
    headers_a = {**shop_a.auth, **CSRF}
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers_a,
        json={
            "slug": "noor-cafe",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": True,
            "welcome_note": "قهوة مختصة <img src=x onerror=alert(1)>",
        },
    )

    # Create an unavailable product and an available product with an HTML tag in its name.
    p_hidden = await client.post(
        "/api/v1/products",
        headers=headers_a,
        json={"name": "صنف مخفي", "price": 1500, "available": False},
    )
    assert p_hidden.status_code == 201
    p_shown = await client.post(
        "/api/v1/products",
        headers=headers_a,
        json={"name": "سبانيش لاتيه <b>بارد</b>", "price": 2200, "available": True},
    )
    assert p_shown.status_code == 201

    # Another tenant with tables: its table UUID must never resolve under shop_a's public menu.
    shop_b = await signup_tenant(client, "مطعم جار", "restaurant")
    tables_b = (
        await client.get("/api/v1/storefront/settings", headers={**shop_b.auth, **CSRF})
    ).json()["tables"]
    foreign_table_id = tables_b[0]["id"]

    pub = await client.get(f"/api/v1/storefront/public/noor-cafe?table={foreign_table_id}")
    assert pub.status_code == 200, pub.text
    body = pub.json()
    assert "<script>" not in body["shop"]["name"]
    assert "<img" not in body["shop"]["welcome_note"]
    assert body["shop"]["eastern_digits"] is True
    assert body["table"] is None
    names = [p["name"] for p in body["products"]]
    assert "صنف مخفي" not in names
    assert "سبانيش لاتيه بارد" in names
    # Internal fields like cost or low_stock_milli are never leaked.
    for prod in body["products"]:
        assert "cost" not in prod
        assert "low_stock_milli" not in prod

    # Turning the public menu off hides it behind 404 «غير موجود.».
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers_a,
        json={
            "slug": "noor-cafe",
            "enabled": False,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": True,
            "welcome_note": "",
        },
    )
    off = await client.get("/api/v1/storefront/public/noor-cafe")
    assert off.status_code == 404
    assert off.json()["message"] == "غير موجود."
