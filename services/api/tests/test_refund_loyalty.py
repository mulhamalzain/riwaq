"""M12.5 (owner batch 2026-12-14). A refund takes back the stamps the refunded units earned (the
free unit of a reward is the last to be counted as refunded); a full refund of a sale that used a
full card gives the card's stamps back; a full refund gives a discount code's use back. The sale
says who it was for, so the refund screen can offer «نقاط»."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant
from tests.test_credit_ledger import CUSTOMERS, _customer
from tests.test_pos_api import catalog, key, open_shift, product

REWARDS = "/api/v1/loyalty/rewards"


async def _stamps(client: AsyncClient, s: Session, customer: str) -> int:
    res = await client.get(f"{CUSTOMERS}/{customer}/loyalty", headers=s.auth)
    assert res.status_code == 200, res.text
    return int(res.json()["cards"][0]["stamps"])


async def _sale(client: AsyncClient, s: Session, body: dict[str, Any]) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/sales", json={"idempotency_key": key(), **body}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _refund(client: AsyncClient, s: Session, sale: dict[str, Any], qty: int) -> Any:
    return await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "cash",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": qty * 1000}],
        },
        headers=s.auth,
    )


async def test_a_refund_takes_back_stamps_and_a_full_one_gives_the_reward_back(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى استرجاع الأختام")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    res = await client.post(
        REWARDS, json={"product_id": latte["id"], "stamps_needed": 2}, headers=s.auth
    )
    card = res.json()
    await open_shift(client, s)
    customer = await _customer(client, s)
    line = {"product_id": latte["id"], "qty_milli": 3000}

    three = await _sale(
        client,
        s,
        {
            "customer_id": customer,
            "items": [line],
            "payments": [{"method": "cash", "amount": price * 3}],
        },
    )
    assert three["customer_id"] == customer
    assert await _stamps(client, s, customer) == 3
    assert (await _refund(client, s, three, 2)).status_code == 201
    assert await _stamps(client, s, customer) == 1
    assert (await _refund(client, s, three, 1)).status_code == 201
    assert await _stamps(client, s, customer) == 0

    two = {"product_id": latte["id"], "qty_milli": 2000}
    await _sale(
        client,
        s,
        {
            "customer_id": customer,
            "items": [two],
            "payments": [{"method": "cash", "amount": price * 2}],
        },
    )
    assert await _stamps(client, s, customer) == 2  # full
    free = await _sale(
        client,
        s,
        {
            "customer_id": customer,
            "reward_id": card["id"],
            "items": [two],
            "payments": [{"method": "cash", "amount": price}],
        },
    )
    assert await _stamps(client, s, customer) == 1  # -2 used, +1 for the paid latte
    # One latte back: that is the paid one (the free one counts last), so its stamp goes.
    assert (await _refund(client, s, free, 1)).status_code == 201
    assert await _stamps(client, s, customer) == 0
    # The rest back: the sale is fully refunded, so the full card comes back.
    assert (await _refund(client, s, free, 1)).status_code == 201
    assert await _stamps(client, s, customer) == 2


async def test_a_full_refund_gives_the_code_its_use_back(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى استرجاع الرمز")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    made = await client.post(
        "/api/v1/coupons",
        json={"code": "ONCE", "kind": "amount", "value": 100, "max_uses": 1},
        headers=s.auth,
    )
    assert made.status_code == 201, made.text
    body = {
        "coupon_code": "ONCE",
        "items": [{"product_id": latte["id"], "qty_milli": 2000}],
        "payments": [{"method": "cash", "amount": price * 2 - 100}],
    }
    sale = await _sale(client, s, body)
    assert (await _refund(client, s, sale, 1)).status_code == 201
    again = await client.post(
        "/api/v1/sales", json={"idempotency_key": key(), **body}, headers=s.auth
    )
    assert (again.status_code, again.json()["message"]) == (
        422,
        "استُخدم هذا الرمز العدد المسموح به.",
    )  # a partial refund keeps the use
    assert (await _refund(client, s, sale, 1)).status_code == 201
    listed = (await client.get("/api/v1/coupons", headers=s.auth)).json()["items"]
    assert listed[0]["uses"] == 0
    await _sale(client, s, body)  # usable again
