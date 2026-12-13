"""M12.3 (PRD 13.6 «بطاقات الهدايا: إصدار، رصيد، استخدام جزئي، تاريخ انتهاء»). The cashier
issues a card the customer pays for (cash goes into the drawer); the card has a 12-digit number,
a balance and an expiry date. It pays all or part of a sale; what is left stays on the card.
An expired, empty or unknown card is refused in Arabic. A refund «بطاقة هدية» puts the amount
back on the card that paid. The book is append-only and per shop."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, key, open_shift, product

CARDS = "/api/v1/gift-cards"


async def _issue(
    client: AsyncClient, s: Session, amount: int = 10000, paid: str = "cash", **extra: Any
) -> dict[str, Any]:
    res = await client.post(
        CARDS, json={"amount": amount, "paid_method": paid, **extra}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _pay(
    client: AsyncClient, s: Session, item: dict[str, Any], qty: int, payments: list[dict[str, Any]]
) -> Any:
    return await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": item["id"], "qty_milli": qty * 1000}],
            "payments": payments,
        },
        headers=s.auth,
    )


async def test_the_cashier_issues_a_card_and_its_cash_goes_into_the_drawer(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="مقهى بطاقات الهدايا")
    no_shift = await client.post(
        CARDS, json={"amount": 5000, "paid_method": "cash"}, headers=s.auth
    )
    assert no_shift.status_code == 409
    shift = await open_shift(client, s, float_=10000)
    cashier = await _staff_auth(client, sms, s, "cashier")
    res = await client.post(CARDS, json={"amount": 10000, "paid_method": "cash"}, headers=cashier)
    assert res.status_code == 201, res.text
    card = res.json()
    assert len(card["code"]) == 12 and card["code"].isdigit()
    assert (card["amount"], card["balance"], card["status"]) == (10000, 10000, "active")
    assert card["expires_at"] is not None

    kitchen = await _staff_auth(client, sms, s, "kitchen")
    refused = await client.post(
        CARDS, json={"amount": 5000, "paid_method": "cash"}, headers=kitchen
    )
    assert refused.status_code == 403
    for bad in (0, 99, 1_000_001):
        too = await client.post(CARDS, json={"amount": bad, "paid_method": "cash"}, headers=s.auth)
        assert too.status_code == 422, bad

    report = (await client.get(f"/api/v1/shifts/{shift['id']}/report", headers=s.auth)).json()
    assert report["cash_in"] == 10000
    assert report["expected_cash"] == 20000

    by_card = await _issue(client, s, amount=5000, paid="card")
    report = (await client.get(f"/api/v1/shifts/{shift['id']}/report", headers=s.auth)).json()
    assert report["expected_cash"] == 20000  # paid by card: nothing in the drawer
    listed = (await client.get(CARDS, headers=s.auth)).json()["items"]
    assert [c["code"] for c in listed] == [by_card["code"], card["code"]]


async def test_a_card_pays_part_of_a_sale_and_keeps_the_rest(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الدفع بالبطاقة")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    card = await _issue(client, s, amount=price * 3)

    looked = await client.get(f"{CARDS}/{card['code']}", headers=s.auth)
    assert (looked.status_code, looked.json()["balance"]) == (200, price * 3)

    sale = await _pay(
        client,
        s,
        latte,
        2,
        [{"method": "gift_card", "amount": price * 2, "gift_card_code": card["code"]}],
    )
    assert sale.status_code == 201, sale.text
    assert (await client.get(f"{CARDS}/{card['code']}", headers=s.auth)).json()["balance"] == price

    # Two lattes with one left on the card: the card pays what it has, cash pays the rest.
    low = await _pay(
        client,
        s,
        latte,
        2,
        [{"method": "gift_card", "amount": price * 2, "gift_card_code": card["code"]}],
    )
    assert (low.status_code, low.json()["message"]) == (422, "رصيد بطاقة الهدية لا يكفي.")
    split = await _pay(
        client,
        s,
        latte,
        2,
        [
            {"method": "gift_card", "amount": price, "gift_card_code": card["code"]},
            {"method": "cash", "amount": price},
        ],
    )
    assert split.status_code == 201, split.text
    used = (await client.get(f"{CARDS}/{card['code']}", headers=s.auth)).json()
    assert (used["balance"], used["status"]) == (0, "empty")

    no_code = await _pay(client, s, latte, 1, [{"method": "gift_card", "amount": price}])
    assert (no_code.status_code, no_code.json()["message"]) == (422, "أدخل رقم بطاقة الهدية.")
    wrong = await _pay(
        client,
        s,
        latte,
        1,
        [{"method": "gift_card", "amount": price, "gift_card_code": "000000000000"}],
    )
    assert (wrong.status_code, wrong.json()["message"]) == (404, "رقم بطاقة الهدية غير صحيح.")


async def test_an_expired_card_is_refused(client: AsyncClient, owner_engine: AsyncEngine) -> None:
    s = await signup_tenant(client, name="مقهى البطاقة المنتهية")
    latte = product(await catalog(client, s), "لاتيه")
    await open_shift(client, s)
    card = await _issue(client, s, amount=5000, valid_months=6)
    async with owner_engine.begin() as conn:
        await conn.execute(
            text("update gift_cards set expires_at = now() - interval '1 day' where code=:c"),
            {"c": card["code"]},
        )
    looked = (await client.get(f"{CARDS}/{card['code']}", headers=s.auth)).json()
    assert (looked["status"], looked["balance"]) == ("expired", 5000)
    res = await _pay(
        client,
        s,
        latte,
        1,
        [{"method": "gift_card", "amount": latte["price"], "gift_card_code": card["code"]}],
    )
    assert (res.status_code, res.json()["message"]) == (422, "انتهت صلاحية بطاقة الهدية.")


async def test_a_refund_goes_back_on_the_card_and_another_shop_cannot_use_it(
    client: AsyncClient,
) -> None:
    a = await signup_tenant(client, name="مقهى أ للبطاقات")
    b = await signup_tenant(client, name="مقهى ب للبطاقات")
    latte = product(await catalog(client, a), "لاتيه")
    price = latte["price"]
    await open_shift(client, a)
    card = await _issue(client, a, amount=price * 2)
    sale = (
        await _pay(
            client,
            a,
            latte,
            1,
            [{"method": "gift_card", "amount": price, "gift_card_code": card["code"]}],
        )
    ).json()
    back = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "gift_card",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=a.auth,
    )
    assert back.status_code == 201, back.text
    assert (await client.get(f"{CARDS}/{card['code']}", headers=a.auth)).json()[
        "balance"
    ] == price * 2

    cash_sale = (await _pay(client, a, latte, 1, [{"method": "cash", "amount": price}])).json()
    not_card = await client.post(
        f"/api/v1/sales/{cash_sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "gift_card",
            "items": [{"order_item_id": cash_sale["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=a.auth,
    )
    assert (not_card.status_code, not_card.json()["message"]) == (
        422,
        "لم تُدفع هذه العملية ببطاقة هدية.",
    )

    assert (await client.get(f"{CARDS}/{card['code']}", headers=b.auth)).status_code == 404
    latte_b = product(await catalog(client, b), "لاتيه")
    await open_shift(client, b)
    other = await _pay(
        client,
        b,
        latte_b,
        1,
        [{"method": "gift_card", "amount": price, "gift_card_code": card["code"]}],
    )
    assert other.status_code == 404
