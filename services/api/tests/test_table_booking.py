"""M10.5 (PRD 13.8 «الحجوزات»): a restaurant books tables. Each booking takes its table for the
time (90 minutes by default); the database refuses a second booking on the same table at an
overlapping time, in Arabic. A guest who does not come is marked «لم يحضر»."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant

BOOKINGS = "/api/v1/records/table_booking"


def at(hour: int, minute: int = 0) -> str:
    return f"2026-12-24T{hour:02d}:{minute:02d}:00+03:00"


async def _book(client: AsyncClient, s: Session, **data: Any) -> Any:
    body = {"customer_name": "سالم", "people": 4, "table": "table_1", "starts_at": at(19)}
    return await client.post(BOOKINGS, json={"data": {**body, **data}}, headers=s.auth)


async def test_restaurant_books_tables_without_overlaps(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الحجز", business_type="restaurant")
    first = await _book(client, s)
    assert first.status_code == 201, first.text
    assert first.json()["data"]["duration"] == 90 and first.json()["data"]["status"] == "confirmed"
    clash = await _book(client, s, customer_name="فهد", starts_at=at(19, 30))
    assert (clash.status_code, clash.json()["message"]) == (
        409,
        "هذا الموعد محجوز عند طاولة 1. اختر وقتًا آخر.",
    )
    assert (await _book(client, s, table="table_2", starts_at=at(19, 30))).status_code == 201
    assert (await _book(client, s, starts_at=at(20, 30))).status_code == 201  # right after

    no_show = await client.patch(
        f"{BOOKINGS}/{first.json()['id']}", json={"data": {"status": "no_show"}}, headers=s.auth
    )
    assert no_show.status_code == 200, no_show.text


async def test_only_seated_businesses_get_table_bookings(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة بلا حجز", business_type="grocery")
    config = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    assert "table_booking" not in {e["key"] for e in config["entities"]}
