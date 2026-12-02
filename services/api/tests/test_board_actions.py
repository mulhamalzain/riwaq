"""M9.2 (PRD 18.2 path 2): a stage board can tell the customer «سيارتك جاهزة» once, and an item
on it can be paid at the cashier. Everything is off unless the board's config says so."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.tenancy import tenant_connection
from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_pos_api import catalog, key, open_shift

CARS = "/api/v1/records/car_visit"
CAR = {"plate": "أ ب ج 1234", "phone": "0551234567", "stage": "waiting"}


async def _car(client: AsyncClient, s: Session, **data: Any) -> dict[str, Any]:
    res = await client.post(CARS, json={"data": {**CAR, **data}}, headers=s.auth)
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _move(client: AsyncClient, s: Session, car: str, stage: str) -> dict[str, Any]:
    res = await client.patch(f"{CARS}/{car}", json={"data": {"stage": stage}}, headers=s.auth)
    assert res.status_code == 200, res.text
    return dict(res.json())


def _texts(sms: FakeSms, phone: str = "0551234567") -> list[str]:
    return [m for to, m in sms.sent if to == phone]


async def test_ready_message_is_sent_once(client: AsyncClient, sms: FakeSms) -> None:
    s = await signup_tenant(client, name="مغسلة اللمعة", business_type="car_wash")
    car = await _car(client, s)
    assert (await _move(client, s, car["id"], "washing"))["message"] is None
    assert _texts(sms) == []
    assert (await _move(client, s, car["id"], "ready"))["message"] == "sent"
    assert _texts(sms) == ["سيارتك جاهزة — مغسلة اللمعة. رقم اللوحة: أ ب ج 1234."]
    # Back and forth, or saving another field: the customer is not told again.
    await _move(client, s, car["id"], "washing")
    assert (await _move(client, s, car["id"], "ready"))["message"] is None
    assert len(_texts(sms)) == 1


async def test_no_phone_means_no_message(client: AsyncClient, sms: FakeSms) -> None:
    s = await signup_tenant(client, name="مغسلة بلا جوال", business_type="car_wash")
    before = len(sms.sent)
    car = await _car(client, s, phone=None)
    assert (await _move(client, s, car["id"], "ready"))["message"] is None
    assert len(sms.sent) == before


async def test_a_failing_provider_never_blocks_the_board(
    client: AsyncClient, sms: FakeSms, app_engine: AsyncEngine, monkeypatch: Any
) -> None:
    s = await signup_tenant(client, name="مغسلة العطل", business_type="car_wash")
    car = await _car(client, s)

    async def broken(phone: str, message: str) -> None:
        raise RuntimeError("provider down")

    monkeypatch.setattr(sms, "send", broken)
    moved = await _move(client, s, car["id"], "ready")
    assert moved["message"] == "failed"
    assert moved["data"]["stage"] == "ready"
    monkeypatch.undo()
    # Not sent yet, so moving it again tries again.
    await _move(client, s, car["id"], "washing")
    assert (await _move(client, s, car["id"], "ready"))["message"] == "sent"
    async with tenant_connection(app_engine, s.tenant_id) as conn:  # type: ignore[arg-type]
        rows = (await conn.execute(text("select status, phone_last4 from message_log"))).all()
    assert sorted(r.status for r in rows) == ["failed", "sent"]
    assert {r.phone_last4 for r in rows} == {"4567"}  # never the whole number


async def test_message_log_is_isolated(client: AsyncClient, app_engine: AsyncEngine) -> None:
    a = await signup_tenant(client, name="مغسلة أ", business_type="car_wash")
    b = await signup_tenant(client, name="مغسلة ب", business_type="car_wash")
    car = await _car(client, a)
    await _move(client, a, car["id"], "ready")
    async with tenant_connection(app_engine, b.tenant_id) as conn:  # type: ignore[arg-type]
        assert (await conn.execute(text("select count(*) from message_log"))).scalar() == 0


async def _pay(client: AsyncClient, s: Session, record_id: str, **extra: Any) -> Any:
    p = (await catalog(client, s))["products"][0]
    return await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": p["id"], "qty_milli": 1000}],
            "payments": [{"method": "card", "amount": p["price"]}],
            "record_id": record_id,
            **extra,
        },
        headers=s.auth,
    )


async def test_paying_for_a_car_marks_it_paid_once(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مغسلة الدفع", business_type="car_wash")
    await open_shift(client, s)
    car = await _car(client, s)
    assert car["paid"] is False
    sale = await _pay(client, s, car["id"])
    assert sale.status_code == 201, sale.text
    rows = (await client.get(CARS, headers=s.auth)).json()["items"]
    assert [r["paid"] for r in rows] == [True]
    again = await _pay(client, s, car["id"])
    assert again.status_code == 409
    assert again.json()["message"] == "دُفعت هذه العملية من قبل."
    # Fully refunded: it can be paid again.
    sold = sale.json()
    refund = await client.post(
        f"/api/v1/sales/{sold['id']}/refund",
        json={
            "reason": "تراجع العميل",
            "method": "card",
            "items": [
                {"order_item_id": i["id"], "qty_milli": i["qty_milli"]} for i in sold["items"]
            ],
        },
        headers=s.auth,
    )
    assert refund.status_code == 201, refund.text
    assert (await client.get(f"{CARS}/{car['id']}", headers=s.auth)).json()["paid"] is False
    assert (await _pay(client, s, car["id"])).status_code == 201


async def test_cannot_pay_for_another_shops_item(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مغسلة أ", business_type="car_wash")
    b = await signup_tenant(client, name="مغسلة ب", business_type="car_wash")
    await open_shift(client, b)
    car = await _car(client, a)
    res = await _pay(client, b, car["id"])
    assert (res.status_code, res.json()["message"]) == (404, "غير موجود.")
    assert (await client.get(f"{CARS}/{car['id']}", headers=a.auth)).json()["paid"] is False
