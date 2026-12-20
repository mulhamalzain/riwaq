from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_devices_crud_pairing_and_rls(client: AsyncClient) -> None:
    t1 = await signup_tenant(client, "مقهى الأجهزة", "cafe")
    t2 = await signup_tenant(client, "متجر معزول", "cafe")
    h1 = {**t1.auth, **CSRF}
    h2 = {**t2.auth, **CSRF}

    # Create a receipt printer
    created = await client.post(
        "/api/v1/devices",
        headers=h1,
        json={
            "name": "طابعة الكاشير الرئيسية",
            "kind": "receipt_printer",
            "connection_type": "fake",
            "address": "fake://printer-1",
            "paper_width_mm": 80,
            "is_default": True,
        },
    )
    assert created.status_code == 201
    dev = created.json()
    assert dev["name"] == "طابعة الكاشير الرئيسية"
    assert dev["paper_width_mm"] == 80
    assert len(dev["pairing_code"]) == 6

    # List returns only t1's device
    listed1 = await client.get("/api/v1/devices", headers=h1)
    assert listed1.status_code == 200
    assert len(listed1.json()["items"]) == 1

    listed2 = await client.get("/api/v1/devices", headers=h2)
    assert listed2.status_code == 200
    assert listed2.json()["items"] == []

    # Cross-tenant patch/delete rejected with 404
    cross = await client.patch(
        f"/api/v1/devices/{dev['id']}",
        headers=h2,
        json={"name": "اختراق"},
    )
    assert cross.status_code == 404

    # Regenerate pairing code
    regen = await client.post(
        f"/api/v1/devices/{dev['id']}/pairing-code",
        headers=h1,
    )
    assert regen.status_code == 200
    assert len(regen.json()["pairing_code"]) == 6

    # Update & delete
    upd = await client.patch(
        f"/api/v1/devices/{dev['id']}",
        headers=h1,
        json={"paper_width_mm": 58, "is_default": False},
    )
    assert upd.status_code == 200
    assert upd.json()["paper_width_mm"] == 58

    rem = await client.delete(f"/api/v1/devices/{dev['id']}", headers=h1)
    assert rem.status_code == 204


@pytest.mark.asyncio
async def test_devices_require_settings_edit_permission(client: AsyncClient, sms: FakeSms) -> None:
    t1 = await signup_tenant(client, "متجر الصلاحيات", "cafe")
    h1 = {**t1.auth, **CSRF}

    cashier_phone = new_phone()
    inv = await client.post(
        "/api/v1/staff",
        headers=h1,
        json={"display_name": "كاشير الأجهزة", "phone": cashier_phone, "role_key": "cashier"},
    )
    assert inv.status_code == 201

    cs = await login_with_otp(client, sms, cashier_phone)
    sel = await client.post(
        "/api/v1/auth/select-tenant",
        headers={**cs.auth, **CSRF},
        json={"tenant_id": t1.tenant_id},
    )
    assert sel.status_code == 200
    hc = {"Authorization": f"Bearer {sel.json()['access_token']}", **CSRF}

    res = await client.post(
        "/api/v1/devices",
        headers=hc,
        json={
            "name": "طابعة",
            "kind": "receipt_printer",
            "connection_type": "fake",
            "address": "fake://p",
            "paper_width_mm": 80,
        },
    )
    assert res.status_code == 403
