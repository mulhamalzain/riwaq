"""ZATCA wired into sales and refunds; VAT profile; reporting and health (PRD 14.2)."""

from __future__ import annotations

import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.tenancy import tenant_connection
from tests.api_helpers import Session, signup_tenant


async def _sell_latte(client: AsyncClient, s: Session, qty: int = 1) -> dict[str, Any]:
    cat = (await client.get("/api/v1/catalog", headers=s.auth)).json()
    latte = next(p for p in cat["products"] if p["name"] == "لاتيه")
    res = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": uuid.uuid4().hex,
            "items": [{"product_id": latte["id"], "qty_milli": qty * 1000}],
            "payments": [{"method": "card", "amount": 1600 * qty}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _setup(client: AsyncClient, name: str, vat: str | None = "310000000000003") -> Session:
    s = await signup_tenant(client, name=name, business_type="cafe")
    if vat:
        res = await client.patch(
            "/api/v1/tenant", json={"vat_number": vat, "cr_number": "1010010000"}, headers=s.auth
        )
        assert res.status_code == 200, res.text
    await client.post("/api/v1/shifts/open", json={"opening_float": 0}, headers=s.auth)
    return s


async def test_invalid_vat_is_rejected_in_arabic(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الضريبة الخاطئة", business_type="cafe")
    res = await client.patch("/api/v1/tenant", json={"vat_number": "123"}, headers=s.auth)
    assert res.status_code == 422
    assert (
        res.json()["message"] == "الرقم الضريبي غير صحيح. يتكوّن من 15 رقمًا ويبدأ وينتهي بالرقم 3."
    )


async def test_new_business_without_vat_is_not_registered(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى جديد بلا فواتير", business_type="cafe")
    assert (await client.get("/api/v1/zatca/health", headers=s.auth)).json()[
        "state"
    ] == "not_registered"


async def test_without_vat_invoices_are_not_registered(client: AsyncClient) -> None:
    s = await _setup(client, "مقهى بلا تسجيل", vat=None)
    sale = await _sell_latte(client, s)
    assert sale["invoice"]["zatca"]["status"] == "not_registered"
    assert sale["invoice"]["zatca"]["qr_svg"] is None
    assert (await client.get("/api/v1/zatca/health", headers=s.auth)).json()[
        "state"
    ] == "not_registered"


async def test_sale_and_credit_note_are_signed_in_one_chain(client: AsyncClient) -> None:
    s = await _setup(client, "مقهى السلسلة")
    sale = await _sell_latte(client, s, qty=2)
    z = sale["invoice"]["zatca"]
    assert (z["status"], z["icv"]) == ("pending", 1)
    assert z["qr_svg"].startswith("<svg")
    item = sale["items"][0]["id"]
    refund = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "طلب خاطئ",
            "method": "card",
            "items": [{"order_item_id": item, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert refund.status_code == 201, refund.text
    assert refund.json()["credit_note"]["zatca"]["icv"] == 2
    health = (await client.get("/api/v1/zatca/health", headers=s.auth)).json()
    assert (health["state"], health["pending"]) == ("ok", 2)
    report = (await client.post("/api/v1/zatca/report", headers=s.auth)).json()
    assert report == {"accepted": 2, "rejected": 0}
    assert (await client.get("/api/v1/zatca/health", headers=s.auth)).json()["pending"] == 0


async def test_signed_xml_cannot_be_changed(client: AsyncClient, app_engine: AsyncEngine) -> None:
    s = await _setup(client, "مقهى الختم")
    await _sell_latte(client, s)
    try:
        async with tenant_connection(app_engine, uuid.UUID(s.tenant_id)) as conn:
            await conn.execute(text("update zatca_documents set xml='<x/>'"))
    except DBAPIError as exc:
        assert "permission denied" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("signed XML must be immutable")


async def test_device_key_is_encrypted_at_rest(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await _setup(client, "مقهى المفتاح")
    await _sell_latte(client, s)
    async with owner_engine.connect() as conn:
        blob = (
            await conn.execute(
                text("select private_key_enc from zatca_devices where tenant_id=:t"),
                {"t": s.tenant_id},
            )
        ).scalar_one()
    assert b"PRIVATE KEY" not in bytes(blob)
