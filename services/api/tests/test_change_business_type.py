"""M9.7 (PRD 11.4): change the business type later. «دمج» adds the new type's screens and keeps the
current ones; «استبدال» swaps the screens for the new type's. Both are previewed first, the previous
version stays restorable, and data is never deleted."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import Session, signup_tenant

CHANGE = "/api/v1/config/business-type"


async def _config(client: AsyncClient, s: Session) -> dict[str, Any]:
    return dict((await client.get("/api/v1/config", headers=s.auth)).json())


def _entities(cfg: dict[str, Any]) -> set[str]:
    return {e["key"] for e in cfg["config"]["entities"] if not e.get("deleted_at")}


async def test_preview_then_merge_keeps_what_the_shop_has(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مغسلة تتوسع", business_type="car_wash")
    before = await _config(client, s)
    body = {"business_type": "barber", "mode": "merge"}
    preview = await client.post(f"{CHANGE}/preview", json=body, headers=s.auth)
    assert preview.status_code == 200, preview.text
    assert any("حجز" in c for c in preview.json()["changes"])
    assert (await _config(client, s))["version"] == before["version"]  # preview saves nothing

    res = await client.post(CHANGE, json=body, headers=s.auth)
    assert res.status_code == 200, res.text
    after = await _config(client, s)
    assert _entities(before) | {"chair_booking"} <= _entities(after)
    assert after["config"]["business_type"] == "barber"
    me = (await client.get("/api/v1/me", headers=s.auth)).json()
    assert me["tenant"]["business_type"] == "barber"


async def test_replace_swaps_screens_but_keeps_data_and_a_copy(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مغسلة تتغير", business_type="car_wash")
    car = await client.post(
        "/api/v1/records/car_visit",
        json={"data": {"plate": "أ ب ج 1234", "stage": "waiting"}},
        headers=s.auth,
    )
    assert car.status_code == 201, car.text
    before = await _config(client, s)
    res = await client.post(
        CHANGE, json={"business_type": "barber", "mode": "replace"}, headers=s.auth
    )
    assert res.status_code == 200, res.text
    after = await _config(client, s)
    assert "car_visit" not in _entities(after) and "chair_booking" in _entities(after)
    async with owner_engine.connect() as conn:  # the car is still stored
        kept = (
            await conn.execute(
                text("select count(*) from records where id=:id"), {"id": car.json()["id"]}
            )
        ).scalar_one()
    assert kept == 1
    # The copy: the previous version can be restored, and the car shows again.
    restored = await client.post(
        f"/api/v1/config/versions/{before['version']}/restore", headers=s.auth
    )
    assert restored.status_code == 200, restored.text
    cars = await client.get("/api/v1/records/car_visit", headers=s.auth)
    assert [r["id"] for r in cars.json()["items"]] == [car.json()["id"]]


async def test_unknown_or_same_type_is_refused(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى ثابت", business_type="cafe")
    for body in (
        {"business_type": "spaceship", "mode": "merge"},
        {"business_type": "cafe", "mode": "replace"},
    ):
        res = await client.post(f"{CHANGE}/preview", json=body, headers=s.auth)
        assert res.status_code == 422, body


async def test_the_change_list_uses_plain_words(client: AsyncClient) -> None:
    """No technical words («كيان») for owners: the change names the data by what they call it."""
    s = await signup_tenant(client, name="مغسلة الكلمات", business_type="car_wash")
    for mode in ("merge", "replace"):
        res = await client.post(
            f"{CHANGE}/preview", json={"business_type": "barber", "mode": mode}, headers=s.auth
        )
        changes = res.json()["changes"]
        assert not any("كيان" in c for c in changes), changes
        assert "إضافة نوع بيانات: حجوزات الكراسي" in changes
    assert "إزالة نوع بيانات: طابور السيارات (البيانات المحفوظة تبقى)" in changes
