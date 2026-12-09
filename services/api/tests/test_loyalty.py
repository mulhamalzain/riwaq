"""M12.1 (PRD 13.6 «الولاء: نقاط لكل ريال ... مع تاريخ انتهاء للنقاط»، 13.2 الدفع بالنقاط).
The owner turns the points program on and sets how many points a riyal earns and what a point is
worth. A sale for a known customer earns points on what was not paid with points; the cashier can
pay part of a sale with points; points expire after the days the owner chose; a refund takes back
the points the refunded part earned and returns points that paid for it. The ledger is per shop."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_credit_ledger import CUSTOMERS, _customer
from tests.test_pos_api import catalog, key, open_shift, product

LOYALTY = "/api/v1/loyalty"


async def _turn_on(client: AsyncClient, s: Session, **extra: Any) -> dict[str, Any]:
    body = {"enabled": True, "points_per_riyal": 1, "point_value": 5, **extra}
    res = await client.put(LOYALTY, json=body, headers=s.auth)
    assert res.status_code == 200, res.text
    return dict(res.json())


async def _points(client: AsyncClient, s: Session, customer: str) -> dict[str, Any]:
    res = await client.get(f"{CUSTOMERS}/{customer}/loyalty", headers=s.auth)
    assert res.status_code == 200, res.text
    return dict(res.json())


async def _sale(
    client: AsyncClient, s: Session, customer: str | None, payments: list[dict[str, Any]], qty: int
) -> Any:
    milk = product(await catalog(client, s), "حليب لتر")  # 6.00
    body: dict[str, Any] = {
        "idempotency_key": key(),
        "items": [{"product_id": milk["id"], "qty_milli": qty * 1000}],
        "payments": payments,
    }
    if customer:
        body["customer_id"] = customer
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


async def test_the_program_is_off_until_the_owner_turns_it_on(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="بقالة النقاط", business_type="grocery")
    start = (await client.get(LOYALTY, headers=s.auth)).json()
    assert (start["enabled"], start["points_per_riyal"], start["point_value"]) == (False, 1, 5)
    cashier = await _staff_auth(client, sms, s, "cashier")
    refused = await client.put(LOYALTY, json={"enabled": True}, headers=cashier)
    assert refused.status_code == 403

    await open_shift(client, s)
    customer = await _customer(client, s)
    off = await _sale(client, s, customer, [{"method": "points", "amount": 600}], 1)
    assert (off.status_code, off.json()["message"]) == (422, "برنامج النقاط غير مفعّل.")
    sold = await _sale(client, s, customer, [{"method": "cash", "amount": 1200}], 2)
    assert sold.status_code == 201, sold.text
    assert (await _points(client, s, customer))["balance"] == 0  # nothing earned while off

    got = await _turn_on(client, s, points_per_riyal=2, point_value=10, expiry_days=180)
    assert (got["enabled"], got["points_per_riyal"], got["point_value"], got["expiry_days"]) == (
        True,
        2,
        10,
        180,
    )
    bad = await client.put(LOYALTY, json={"enabled": True, "point_value": 0}, headers=s.auth)
    assert bad.status_code == 422


async def test_earn_on_a_sale_then_pay_with_points(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الكسب", business_type="grocery")
    await _turn_on(client, s)  # 1 point per riyal, a point = 5 halalas
    await open_shift(client, s)
    customer = await _customer(client, s)

    earn = await _sale(client, s, customer, [{"method": "cash", "amount": 6000}], 10)
    assert earn.status_code == 201, earn.text
    first = await _points(client, s, customer)
    assert (first["balance"], first["value"]) == (60, 300)

    no_customer = await _sale(client, s, None, [{"method": "points", "amount": 600}], 1)
    assert (no_customer.status_code, no_customer.json()["message"]) == (
        422,
        "اختر العميل للدفع بالنقاط.",
    )
    too_much = await _sale(
        client,
        s,
        customer,
        [{"method": "points", "amount": 600}, {"method": "cash", "amount": 600}],
        2,
    )
    assert (too_much.status_code, too_much.json()["message"]) == (422, "رصيد النقاط لا يكفي.")

    # 2.00 with points (40 points) and 10.00 cash: the cash part earns 10 points.
    paid = await _sale(
        client,
        s,
        customer,
        [{"method": "points", "amount": 200}, {"method": "cash", "amount": 1000}],
        2,
    )
    assert paid.status_code == 201, paid.text
    after = await _points(client, s, customer)
    assert after["balance"] == 60 - 40 + 10
    assert [(m["kind"], m["points"]) for m in after["moves"]] == [
        ("earn", 10),
        ("redeem", -40),
        ("earn", 60),
    ]


async def test_points_expire_after_the_days_the_owner_chose(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="بقالة الانتهاء", business_type="grocery")
    await _turn_on(client, s, expiry_days=30)
    await open_shift(client, s)
    customer = await _customer(client, s)
    await _sale(client, s, customer, [{"method": "cash", "amount": 1200}], 2)
    await _sale(client, s, customer, [{"method": "cash", "amount": 600}], 1)
    fresh = await _points(client, s, customer)
    assert fresh["balance"] == 18
    assert fresh["next_expiry"] is not None
    async with owner_engine.begin() as conn:  # the first sale's points are now 31 days old
        await conn.execute(
            text(
                "update loyalty_ledger set expires_at = now() - interval '1 day' "
                "where customer_id = :c and points = 12"
            ),
            {"c": customer},
        )
    assert (await _points(client, s, customer))["balance"] == 6


async def test_a_refund_takes_back_earned_points_and_returns_paid_points(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="بقالة استرجاع النقاط", business_type="grocery")
    await _turn_on(client, s)
    await open_shift(client, s)
    customer = await _customer(client, s)
    await _sale(client, s, customer, [{"method": "cash", "amount": 6000}], 10)  # +60
    sale = (
        await _sale(
            client,
            s,
            customer,
            [{"method": "points", "amount": 200}, {"method": "cash", "amount": 1600}],
            3,
        )
    ).json()  # -40 +16
    assert (await _points(client, s, customer))["balance"] == 36

    res = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "cash",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": 3000}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    # The whole sale came back in cash: its 16 earned points are taken back.
    assert (await _points(client, s, customer))["balance"] == 20

    # 1.00 with points (20 points) and 5.00 cash (+5 points).
    sale3 = (
        await _sale(
            client,
            s,
            customer,
            [{"method": "points", "amount": 100}, {"method": "cash", "amount": 500}],
            1,
        )
    ).json()
    assert (await _points(client, s, customer))["balance"] == 20 - 20 + 5
    back = await client.post(
        f"/api/v1/sales/{sale3['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "points",
            "items": [{"order_item_id": sale3["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert back.status_code == 201, back.text
    # Refunded to points: the 6.00 comes back as 120 points; the 5 earned are taken back.
    assert (await _points(client, s, customer))["balance"] == 5 - 5 + 120


async def test_points_of_another_shop(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="بقالة أ للنقاط", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب للنقاط", business_type="grocery")
    customer = await _customer(client, a)
    res = await client.get(f"{CUSTOMERS}/{customer}/loyalty", headers=b.auth)
    assert res.status_code == 404
