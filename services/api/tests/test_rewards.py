"""M12.2 (PRD 13.6 «أختام (كل 6 أكواب السابع مجانًا) ... مع مكافآت»، 18.2 path 19: 6 stamps ->
reward -> redeem). The owner sets a stamp card on a product or a category: each one a known
customer buys earns a stamp; when the card is full the cashier gives the next one free, which
uses the stamps. The free item earns no stamp. Rewards and stamps are per shop."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_credit_ledger import CUSTOMERS, _customer
from tests.test_pos_api import catalog, key, open_shift, product

REWARDS = "/api/v1/loyalty/rewards"


async def _card(
    client: AsyncClient, s: Session, product_id: str, needed: int = 6
) -> dict[str, Any]:
    res = await client.post(
        REWARDS, json={"product_id": product_id, "stamps_needed": needed}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _sale(
    client: AsyncClient,
    s: Session,
    customer: str | None,
    latte: dict[str, Any],
    qty: int,
    pay: int,
    reward: str | None = None,
) -> Any:
    body: dict[str, Any] = {
        "idempotency_key": key(),
        "items": [{"product_id": latte["id"], "qty_milli": qty * 1000}],
        "payments": [{"method": "cash", "amount": pay}],
    }
    if customer:
        body["customer_id"] = customer
    if reward:
        body["reward_id"] = reward
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


async def _cards(
    client: AsyncClient, s: Session, customer: str
) -> list[tuple[str, int, int, bool]]:
    res = await client.get(f"{CUSTOMERS}/{customer}/loyalty", headers=s.auth)
    assert res.status_code == 200, res.text
    return [(c["name"], c["stamps"], c["needed"], c["ready"]) for c in res.json()["cards"]]


async def test_the_owner_sets_a_stamp_card(client: AsyncClient, sms: FakeSms) -> None:
    s = await signup_tenant(client, name="مقهى الأختام")
    latte = product(await catalog(client, s), "لاتيه")
    cashier = await _staff_auth(client, sms, s, "cashier")
    refused = await client.post(
        REWARDS, json={"product_id": latte["id"], "stamps_needed": 6}, headers=cashier
    )
    assert refused.status_code == 403
    bad = await client.post(
        REWARDS, json={"product_id": latte["id"], "stamps_needed": 1}, headers=s.auth
    )
    assert bad.status_code == 422
    card = await _card(client, s, latte["id"])
    assert (card["name"], card["stamps_needed"], card["active"]) == (
        "كل 6 من «لاتيه» والتالي مجانًا",
        6,
        True,
    )
    listed = (await client.get(REWARDS, headers=s.auth)).json()["items"]
    assert [c["id"] for c in listed] == [card["id"]]

    stopped = await client.patch(f"{REWARDS}/{card['id']}", json={"active": False}, headers=s.auth)
    assert (stopped.status_code, stopped.json()["active"]) == (200, False)


async def test_path_19_six_stamps_then_the_seventh_is_free(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المسار 19")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    card = await _card(client, s, latte["id"])
    await open_shift(client, s)
    customer = await _customer(client, s)
    name = card["name"]

    assert (await _sale(client, s, customer, latte, 4, price * 4)).status_code == 201
    assert await _cards(client, s, customer) == [(name, 4, 6, False)]
    early = await _sale(client, s, customer, latte, 1, 0, reward=card["id"])
    assert (early.status_code, early.json()["message"]) == (422, "لم تكتمل الأختام بعد.")
    assert (await _sale(client, s, None, latte, 1, price)).status_code == 201  # no customer
    assert (await _sale(client, s, customer, latte, 2, price * 2)).status_code == 201
    assert await _cards(client, s, customer) == [(name, 6, 6, True)]

    no_customer = await _sale(client, s, None, latte, 1, 0, reward=card["id"])
    assert (no_customer.status_code, no_customer.json()["message"]) == (
        422,
        "اختر العميل لاستبدال المكافأة.",
    )
    water = product(await catalog(client, s), "ماء")
    no_item = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "customer_id": customer,
            "reward_id": card["id"],
            "items": [{"product_id": water["id"], "qty_milli": 1000}],
            "payments": [{"method": "cash", "amount": water["price"]}],
        },
        headers=s.auth,
    )
    assert (no_item.status_code, no_item.json()["message"]) == (
        422,
        "أضف المنتج المجاني إلى الطلب أولًا.",
    )

    # Two lattes with the reward: one is free, the other is paid and earns a stamp.
    free = await _sale(client, s, customer, latte, 2, price, reward=card["id"])
    assert free.status_code == 201, free.text
    assert free.json()["gross"] == price
    assert await _cards(client, s, customer) == [(name, 1, 6, False)]


async def test_a_stopped_card_earns_nothing_and_another_shop_cannot_use_it(
    client: AsyncClient,
) -> None:
    a = await signup_tenant(client, name="مقهى أ للأختام")
    b = await signup_tenant(client, name="مقهى ب للأختام")
    latte_a = product(await catalog(client, a), "لاتيه")
    card = await _card(client, a, latte_a["id"], needed=2)
    await client.patch(f"{REWARDS}/{card['id']}", json={"active": False}, headers=a.auth)
    await open_shift(client, a)
    customer = await _customer(client, a)
    await _sale(client, a, customer, latte_a, 3, latte_a["price"] * 3)
    assert await _cards(client, a, customer) == []  # stopped cards are not shown

    latte_b = product(await catalog(client, b), "لاتيه")
    await open_shift(client, b)
    other = await _customer(client, b)
    res = await _sale(client, b, other, latte_b, 1, 0, reward=card["id"])
    assert res.status_code == 404
