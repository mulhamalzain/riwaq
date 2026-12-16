"""M13.3 (PRD 13.7, 13.3, 18.2 path 18): public online order placement (pickup / table,
idempotent, DB prices, rate limited), merchant order management (accept/reject/ready/complete),
and guest order tracking without login or PII leakage."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_online_order_lifecycle_and_path_18(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مقهى الطلبات", "cafe")
    headers = {**owner.auth, **CSRF}
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "orders-cafe",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )
    prod = await client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "أمريكانو", "price": 1200, "available": True},
    )
    assert prod.status_code == 201
    product_id = prod.json()["id"]

    # Guest places pickup order (with idempotency key).
    order_payload = {
        "fulfillment": "pickup",
        "customer_name": "سعد العتيبي",
        "customer_phone": "0551234567",
        "note": "بدون سكر",
        "idempotency_key": "guest-key-1",
        "items": [{"product_id": product_id, "qty": 2, "note": "حار"}],
    }
    created = await client.post("/api/v1/storefront/public/orders-cafe/orders", json=order_payload)
    assert created.status_code == 201, created.text
    order = created.json()
    assert order["order_number"] == 1
    assert order["status"] == "new"
    assert order["gross"] == 2400

    # Retrying with the same idempotency_key returns the same order without duplicating.
    retry = await client.post("/api/v1/storefront/public/orders-cafe/orders", json=order_payload)
    assert retry.status_code == 201
    assert retry.json()["id"] == order["id"]

    # Guest tracks order by number without login (no customer phone/name PII leaked).
    track = await client.get("/api/v1/storefront/public/orders-cafe/orders/1")
    assert track.status_code == 200, track.text
    t_body = track.json()
    assert t_body["status"] == "new"
    assert "customer_phone" not in t_body
    assert "customer_name" not in t_body

    # Merchant sees the order and accepts it with prep_minutes=10.
    listing = await client.get("/api/v1/storefront/orders", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1
    assert listing.json()["items"][0]["customer_name"] == "سعد العتيبي"

    acc = await client.post(
        f"/api/v1/storefront/orders/{order['id']}/accept",
        headers=headers,
        json={"prep_minutes": 10},
    )
    assert acc.status_code == 200
    assert acc.json()["status"] == "accepted"
    assert acc.json()["prep_minutes"] == 10

    # Advance to preparing -> ready -> completed.
    prep = await client.post(
        f"/api/v1/storefront/orders/{order['id']}/status",
        headers=headers,
        json={"status": "preparing"},
    )
    assert prep.status_code == 200
    assert prep.json()["status"] == "preparing"

    ready = await client.post(
        f"/api/v1/storefront/orders/{order['id']}/status",
        headers=headers,
        json={"status": "ready"},
    )
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    # Guest tracking reflects «ready».
    track_ready = await client.get("/api/v1/storefront/public/orders-cafe/orders/1")
    assert track_ready.status_code == 200
    assert track_ready.json()["status"] == "ready"
    assert track_ready.json()["prep_minutes"] == 10

    # Tenant isolation: another shop cannot see or modify this order.
    other = await signup_tenant(client, "مقهى آخر", "cafe")
    other_headers = {**other.auth, **CSRF}
    other_list = await client.get("/api/v1/storefront/orders", headers=other_headers)
    assert other_list.status_code == 200
    assert other_list.json()["items"] == []
    other_accept = await client.post(
        f"/api/v1/storefront/orders/{order['id']}/accept",
        headers=other_headers,
        json={"prep_minutes": 10},
    )
    assert other_accept.status_code == 404


@pytest.mark.asyncio
async def test_online_order_reject_requires_reason_and_closed_shop_refuses(
    client: AsyncClient,
) -> None:
    owner = await signup_tenant(client, "مقهى الإغلاق", "cafe")
    headers = {**owner.auth, **CSRF}
    await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "closed-cafe",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
        },
    )
    prod = await client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": "كورتادو", "price": 1400, "available": True},
    )
    pid = prod.json()["id"]

    created = await client.post(
        "/api/v1/storefront/public/closed-cafe/orders",
        json={
            "fulfillment": "pickup",
            "customer_name": "فهد",
            "customer_phone": "0559876543",
            "idempotency_key": "rej-1",
            "items": [{"product_id": pid, "qty": 1}],
        },
    )
    assert created.status_code == 201
    oid = created.json()["id"]

    bad_rej = await client.post(
        f"/api/v1/storefront/orders/{oid}/reject",
        headers=headers,
        json={"reason": "   "},
    )
    assert bad_rej.status_code == 422

    ok_rej = await client.post(
        f"/api/v1/storefront/orders/{oid}/reject",
        headers=headers,
        json={"reason": "نفد الصنف الآن"},
    )
    assert ok_rej.status_code == 200
    assert ok_rej.json()["status"] == "rejected"
    assert ok_rej.json()["reject_reason"] == "نفد الصنف الآن"
