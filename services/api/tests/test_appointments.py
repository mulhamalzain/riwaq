"""M9.4 (PRD 13.8, 18.2 path 3): a barber's bookings belong to a chair (service provider) and last
a set number of minutes. Two bookings on the same chair may never overlap: a database exclusion
constraint refuses it, and the server answers in Arabic. Other chairs and other shops are free."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import Session, signup_tenant

BOOKINGS = "/api/v1/records/chair_booking"
TAKEN = "هذا الموعد محجوز عند الكرسي 1. اختر وقتًا آخر."


def at(hour: int, minute: int = 0) -> str:
    return f"2026-12-20T{hour:02d}:{minute:02d}:00+03:00"


async def _book(client: AsyncClient, s: Session, **data: Any) -> Any:
    body = {"customer_name": "سالم", "chair": "chair_1", "starts_at": at(10), "duration": 30}
    return await client.post(BOOKINGS, json={"data": {**body, **data}}, headers=s.auth)


async def test_same_chair_overlap_is_refused_in_arabic(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="حلاق التداخل", business_type="barber")
    first = await _book(client, s)
    assert first.status_code == 201, first.text
    clash = await _book(client, s, customer_name="فهد", starts_at=at(10, 15))
    assert clash.status_code == 409
    assert clash.json()["message"] == TAKEN
    assert clash.json()["fields"] == {"starts_at": TAKEN}
    # Back to back is fine, and so is another chair at the same time.
    assert (await _book(client, s, starts_at=at(10, 30))).status_code == 201
    assert (await _book(client, s, chair="chair_2", starts_at=at(10, 15))).status_code == 201


async def test_moving_a_booking_checks_the_new_time(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="حلاق النقل", business_type="barber")
    a = (await _book(client, s)).json()
    b = (await _book(client, s, starts_at=at(11))).json()
    res = await client.patch(
        f"{BOOKINGS}/{b['id']}", json={"data": {"starts_at": at(10, 10)}}, headers=s.auth
    )
    assert (res.status_code, res.json()["message"]) == (409, TAKEN)
    # A longer service that reaches into the next booking is refused too.
    res = await client.patch(
        f"{BOOKINGS}/{a['id']}", json={"data": {"duration": 90}}, headers=s.auth
    )
    assert res.status_code == 409
    # Moving to a free time works and frees the old time.
    res = await client.patch(
        f"{BOOKINGS}/{b['id']}", json={"data": {"starts_at": at(12)}}, headers=s.auth
    )
    assert res.status_code == 200, res.text
    assert (await _book(client, s, starts_at=at(11))).status_code == 201


async def test_delete_frees_the_time_and_restore_checks_it(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="حلاق الحذف", business_type="barber")
    a = (await _book(client, s)).json()
    assert (await client.delete(f"{BOOKINGS}/{a['id']}", headers=s.auth)).status_code == 204
    assert (await _book(client, s, customer_name="فهد")).status_code == 201
    res = await client.post(f"{BOOKINGS}/{a['id']}/restore", headers=s.auth)
    assert (res.status_code, res.json()["message"]) == (409, TAKEN)
    # The refused restore leaves the booking in the recycle bin.
    assert (await client.get(f"{BOOKINGS}/{a['id']}", headers=s.auth)).status_code == 404


async def test_other_shops_do_not_block_each_other(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="حلاق أ", business_type="barber")
    b = await signup_tenant(client, name="حلاق ب", business_type="barber")
    assert (await _book(client, a)).status_code == 201
    assert (await _book(client, b)).status_code == 201


async def test_the_database_itself_refuses_an_overlap(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="حلاق القيد", business_type="barber")
    first = (await _book(client, s)).json()
    start = datetime(2026, 12, 20, 7, 10, tzinfo=UTC)
    with pytest.raises(IntegrityError, match="appointments_no_overlap"):
        async with owner_engine.begin() as conn:
            await conn.execute(
                text(
                    "insert into appointments (id, tenant_id, entity, provider, during) "
                    "values (:id, :t, 'chair_booking', 'chair_1', tstzrange(:a, :b))"
                ),
                {
                    "id": uuid.uuid4(),
                    "t": s.tenant_id,
                    "a": start,
                    "b": start + timedelta(minutes=30),
                },
            )
    assert first["id"]


def test_the_slot_includes_the_gap_after_the_service() -> None:
    from app.config_engine.schedule import slot_range

    start, end = slot_range("2026-12-20T10:00:00+03:00", 30, 10)
    assert start == datetime(2026, 12, 20, 7, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 20, 7, 40, tzinfo=UTC)


async def test_schedule_fields_must_fit(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="حلاق الإعداد", business_type="barber")
    config = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    raw = config["config"]
    booking = next(e for e in raw["entities"] if e["key"] == "chair_booking")
    booking["schedule"]["duration_field"] = "customer_name"
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": raw, "draft_version": config["draft_version"]},
        headers=s.auth,
    )
    assert res.status_code == 422
    assert "مقدّم الخدمة ووقت البدء والمدة" in res.text
