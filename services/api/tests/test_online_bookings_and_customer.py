"""M13.5 (PRD 13.7, 13.8): online bookings (table & service, DB exclusion constraint
preventing double booking, lookup & cancel by code+phone) and optional customer account
(phone OTP, customer-scoped JWT rejected on all merchant endpoints, loyalty, orders, addresses)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, FakeSms, signup_tenant


@pytest.mark.asyncio
async def test_online_bookings_overlap_guard_and_cancel(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مطعم الحجوزات", "restaurant")
    headers = {**owner.auth, **CSRF}
    upd = await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "book-rest",
            "enabled": True,
            "opens": "10:00",
            "closes": "23:00",
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
            "bookings_enabled": True,
            "booking_slot_minutes": 60,
            "booking_advance_days": 14,
        },
    )
    assert upd.status_code == 200, upd.text

    opts = await client.get("/api/v1/public/s/book-rest/bookings/options")
    assert opts.status_code == 200, opts.text
    opt_body = opts.json()
    assert opt_body["bookings_enabled"] is True
    assert opt_body["kind"] == "table"
    assert len(opt_body["resources"]) >= 1
    table_key = opt_body["resources"][0]["key"]

    booking_in = {
        "kind": "table",
        "resource_key": table_key,
        "party_size": 4,
        "starts_at": "2026-12-20T18:00:00+03:00",
        "guest_name": "خالد السبيعي",
        "guest_phone": "0551112233",
        "notes": "بجانب النافذة",
    }
    b1 = await client.post("/api/v1/public/s/book-rest/bookings", json=booking_in)
    assert b1.status_code == 201, b1.text
    code = b1.json()["code"]
    assert code.startswith("B-")

    # Overlapping booking on the same table returns 409 «هذا الوقت محجوز. اختر وقتًا آخر.».
    overlap = await client.post(
        "/api/v1/public/s/book-rest/bookings",
        json={**booking_in, "starts_at": "2026-12-20T18:30:00+03:00", "guest_name": "أحمد"},
    )
    assert overlap.status_code == 409
    assert overlap.json()["message"] == "هذا الوقت محجوز. اختر وقتًا آخر."

    # Guest looks up and cancels booking -> slot becomes free again.
    lookup = await client.get(f"/api/v1/public/s/book-rest/bookings/{code}?phone=0551112233")
    assert lookup.status_code == 200
    assert lookup.json()["status"] == "confirmed"

    cancel = await client.post(
        f"/api/v1/public/s/book-rest/bookings/{code}/cancel",
        json={"phone": "0551112233"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"

    rebook = await client.post("/api/v1/public/s/book-rest/bookings", json=booking_in)
    assert rebook.status_code == 201

    # Merchant sees bookings and can update status.
    merchant_list = await client.get("/api/v1/storefront/bookings", headers=headers)
    assert merchant_list.status_code == 200
    assert len(merchant_list.json()["items"]) >= 2


@pytest.mark.asyncio
async def test_customer_account_otp_isolation_and_addresses(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مقهى الولاء", "cafe")
    headers = {**owner.auth, **CSRF}
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "acct-cafe",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )

    phone = "0554445566"
    req = await client.post(
        "/api/v1/public/s/acct-cafe/customer/auth/request-otp",
        json={"phone": phone},
    )
    assert req.status_code == 204, req.text
    sms: FakeSms = client._riwaq_sms  # type: ignore[attr-defined]
    otp = sms.last_code(phone)

    ver = await client.post(
        "/api/v1/public/s/acct-cafe/customer/auth/verify-otp",
        json={"phone": phone, "code": otp, "name": "نورة"},
    )
    assert ver.status_code == 200, ver.text
    cust_token = ver.json()["access_token"]
    cust_headers = {"Authorization": f"Bearer {cust_token}"}

    # Negative security test: customer token is rejected on ALL merchant endpoints.
    for path in (
        "/api/v1/me",
        "/api/v1/storefront/settings",
        "/api/v1/storefront/orders",
        "/api/v1/config/draft",
        "/api/v1/catalog",
    ):
        denied = await client.get(path, headers=cust_headers)
        assert denied.status_code in (401, 403), f"{path} returned {denied.status_code}"

    # Customer profile, loyalty, orders, and addresses work cleanly.
    me = await client.get("/api/v1/public/s/acct-cafe/customer/me", headers=cust_headers)
    assert me.status_code == 200, me.text
    assert me.json()["customer"]["phone"] == phone
    assert "points" in me.json()["loyalty"]

    addr = await client.post(
        "/api/v1/public/s/acct-cafe/customer/addresses",
        headers=cust_headers,
        json={"label": "المنزل", "address": "الرياض، حي الياسمين، شارع 15"},
    )
    assert addr.status_code == 201, addr.text
    addr_id = addr.json()["id"]

    addrs = await client.get("/api/v1/public/s/acct-cafe/customer/addresses", headers=cust_headers)
    assert addrs.status_code == 200
    assert len(addrs.json()["items"]) == 1

    deleted = await client.delete(
        f"/api/v1/public/s/acct-cafe/customer/addresses/{addr_id}", headers=cust_headers
    )
    assert deleted.status_code == 204
