"""M13.6 (PRD 13.7, 13.13): delivery zones + fee + min order, curbside (plate+color),
offline deterministic prayer-time auto-pause, Ramadan mode overnight hours, and branded
storefront PWA manifest."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, signup_tenant


@pytest.mark.asyncio
async def test_delivery_curbside_ramadan_and_pwa_manifest(client: AsyncClient) -> None:
    owner = await signup_tenant(client, "مطعم التوصيل", "restaurant")
    headers = {**owner.auth, **CSRF}

    # Create a delivery zone (fee 12.00 SAR, min order 30.00 SAR).
    z_res = await client.post(
        "/api/v1/storefront/delivery-zones",
        headers=headers,
        json={
            "name": "حي الياسمين",
            "fee_halalas": 1200,
            "min_order_halalas": 3000,
            "active": True,
        },
    )
    assert z_res.status_code == 201, z_res.text
    zone_id = z_res.json()["id"]

    # Enable curbside + Ramadan overnight hours (00:00 -> 23:59 open).
    upd = await client.put(
        "/api/v1/storefront/settings",
        headers=headers,
        json={
            "slug": "deliv-rest",
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
            "curbside_enabled": True,
            "ramadan_mode_enabled": True,
            "ramadan_opens": "00:00",
            "ramadan_closes": "23:59",
        },
    )
    assert upd.status_code == 200, upd.text

    prod = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "كبسة دجاج", "price": 2000, "available": True},
        )
    ).json()

    # Manifest is Arabic, RTL, and tenant-branded.
    manifest = await client.get("/api/v1/public/s/deliv-rest/manifest.webmanifest")
    assert manifest.status_code == 200, manifest.text
    assert "application/manifest+json" in manifest.headers["content-type"]
    m_body = manifest.json()
    assert m_body["name"] == "مطعم التوصيل"
    assert m_body["dir"] == "rtl"
    assert m_body["lang"] == "ar"
    assert m_body["start_url"] == "/s/deliv-rest"

    # Delivery below minimum order (20.00 < 30.00) is refused with 422.
    low = await client.post(
        "/api/v1/storefront/public/deliv-rest/orders",
        json={
            "fulfillment": "delivery",
            "delivery_zone_id": zone_id,
            "delivery_address": "الرياض، حي الياسمين، شارع 10",
            "customer_name": "ماجد",
            "customer_phone": "0552223344",
            "idempotency_key": "del-low-1",
            "items": [{"product_id": prod["id"], "qty": 1}],
        },
    )
    assert low.status_code == 422

    # Delivery meeting minimum (2 x 20.00 = 40.00 + 12.00 fee = 52.00) succeeds.
    ok_del = await client.post(
        "/api/v1/storefront/public/deliv-rest/orders",
        json={
            "fulfillment": "delivery",
            "delivery_zone_id": zone_id,
            "delivery_address": "الرياض، حي الياسمين، شارع 10",
            "customer_name": "ماجد",
            "customer_phone": "0552223344",
            "idempotency_key": "del-ok-1",
            "items": [{"product_id": prod["id"], "qty": 2}],
        },
    )
    assert ok_del.status_code == 201, ok_del.text
    assert ok_del.json()["delivery_fee_halalas"] == 1200
    assert ok_del.json()["gross"] == 5200

    # Curbside order with plate & color succeeds.
    curb = await client.post(
        "/api/v1/storefront/public/deliv-rest/orders",
        json={
            "fulfillment": "curbside",
            "car_plate": "أ ب ج 1234",
            "car_color": "أبيض",
            "customer_name": "طارق",
            "customer_phone": "0553334455",
            "idempotency_key": "curb-1",
            "items": [{"product_id": prod["id"], "qty": 1}],
        },
    )
    assert curb.status_code == 201, curb.text
    assert curb.json()["car_plate"] == "أ ب ج 1234"
    assert curb.json()["car_color"] == "أبيض"


def test_prayer_time_calculator_offline_deterministic() -> None:
    from app.storefront.prayer import active_prayer_pause, prayer_times_riyadh

    day = datetime(2026, 12, 18, 12, 0, tzinfo=ZoneInfo("Asia/Riyadh")).date()
    times = prayer_times_riyadh("riyadh", day)
    assert set(times.keys()) == {"الفجر", "الظهر", "العصر", "المغرب", "العشاء"}

    # 5 minutes after Dhuhr adhan -> paused for prayer.
    dhuhr_dt = datetime.combine(day, times["الظهر"], tzinfo=ZoneInfo("Asia/Riyadh"))
    paused, label, reopens = active_prayer_pause(
        "riyadh", 20, now_utc=(dhuhr_dt + timedelta(minutes=5)).astimezone(UTC)
    )
    assert paused is True
    assert label == "الظهر"
    assert reopens is not None

    # 25 minutes after Dhuhr adhan (past 20-min pause) -> not paused.
    paused_after, _, _ = active_prayer_pause(
        "riyadh", 20, now_utc=(dhuhr_dt + timedelta(minutes=25)).astimezone(UTC)
    )
    assert paused_after is False
