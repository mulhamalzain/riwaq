"""M9.3 (PRD 18.2 path 4): a tailor's work order has a deposit and a remaining amount. The server
computes «المتبقي» and the amount of each payment from the order itself; the cashier only collects."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import key, open_shift

ORDERS = "/api/v1/records/tailor_order"
ORDER = {"customer_name": "محمد", "phone": "0551234567", "stage": "cut", "total": 30000}


async def _order(client: AsyncClient, s: Session, **data: Any) -> dict[str, Any]:
    res = await client.post(ORDERS, json={"data": {**ORDER, **data}}, headers=s.auth)
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _pay(client: AsyncClient, s: Session, record: str, part: str, amount: int) -> Any:
    return await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [],
            "payments": [{"method": "card", "amount": amount}],
            "record_id": record,
            "record_part": part,
        },
        headers=s.auth,
    )


async def _get(client: AsyncClient, s: Session, record: str) -> dict[str, Any]:
    return dict((await client.get(f"{ORDERS}/{record}", headers=s.auth)).json())


async def test_remaining_is_computed_by_the_server(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="خياط الحساب", business_type="tailor_men")
    order = await _order(client, s, deposit=10000, remaining=99)
    assert order["data"]["remaining"] == 20000
    res = await client.patch(
        f"{ORDERS}/{order['id']}", json={"data": {"deposit": 5000}}, headers=s.auth
    )
    assert res.json()["data"]["remaining"] == 25000
    assert res.json()["balance"] == 30000 and res.json()["paid_amount"] == 0


async def test_deposit_cannot_exceed_the_total(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="خياط الحد", business_type="tailor_men")
    res = await client.post(ORDERS, json={"data": {**ORDER, "deposit": 40000}}, headers=s.auth)
    assert res.status_code == 422
    assert res.json()["fields"] == {"deposit": "العربون أكبر من المبلغ."}


async def test_deposit_then_remaining_at_the_cashier(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="خياط الدفع", business_type="tailor_men")
    await open_shift(client, s)
    order = await _order(client, s, deposit=10000)
    # The amount comes from the order: a different amount is refused.
    assert (await _pay(client, s, order["id"], "deposit", 5000)).status_code == 422
    sale = await _pay(client, s, order["id"], "deposit", 10000)
    assert sale.status_code == 201, sale.text
    assert [(i["name"], i["gross"]) for i in sale.json()["items"]] == [("عربون: محمد", 10000)]
    got = await _get(client, s, order["id"])
    assert (got["paid_amount"], got["balance"], got["paid"]) == (10000, 20000, False)
    again = await _pay(client, s, order["id"], "deposit", 10000)
    assert (again.status_code, again.json()["message"]) == (409, "دُفعت هذه العملية من قبل.")

    rest = await _pay(client, s, order["id"], "remaining", 20000)
    assert rest.status_code == 201, rest.text
    assert [i["name"] for i in rest.json()["items"]] == ["المتبقي: محمد"]
    got = await _get(client, s, order["id"])
    assert (got["paid_amount"], got["balance"], got["paid"]) == (30000, 0, True)
    assert (await _pay(client, s, order["id"], "remaining", 0)).status_code == 409


async def test_no_deposit_means_paying_the_whole_amount(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="خياط بلا عربون", business_type="tailor_men")
    await open_shift(client, s)
    order = await _order(client, s)
    assert (await _pay(client, s, order["id"], "deposit", 0)).status_code == 409
    assert (await _pay(client, s, order["id"], "remaining", 30000)).status_code == 201
    assert (await _get(client, s, order["id"]))["paid"] is True


async def test_parts_only_for_items_with_a_deposit(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مغسلة الأجزاء", business_type="car_wash")
    await open_shift(client, s)
    car = await client.post(
        "/api/v1/records/car_visit",
        json={"data": {"plate": "أ ب ج 1234", "stage": "waiting"}},
        headers=s.auth,
    )
    res = await _pay(client, s, car.json()["id"], "deposit", 100)
    assert res.status_code == 422


async def test_cannot_collect_for_another_shops_order(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="خياط أ", business_type="tailor_men")
    b = await signup_tenant(client, name="خياط ب", business_type="tailor_men")
    await open_shift(client, b)
    order = await _order(client, a, deposit=10000)
    res = await _pay(client, b, order["id"], "deposit", 10000)
    assert (res.status_code, res.json()["message"]) == (404, "غير موجود.")
