"""Owner batch 2026-12-14: cancel an issued gift card. A reason is required; only what is still on
the card goes back to the customer; cash leaves the open shift's drawer (expected cash goes down),
a card or a transfer refund does not touch it. A cancelled card pays nothing and cannot be
cancelled twice. Whoever may refund may cancel; another shop sees nothing."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_gift_cards import CARDS, _issue, _pay
from tests.test_pos_api import catalog, open_shift, product


async def test_cancelling_returns_only_what_is_left_and_takes_cash_from_the_drawer(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="مقهى إلغاء البطاقات")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    shift = await open_shift(client, s, float_=10000)
    card = await _issue(client, s, amount=5000)  # +50.00 in the drawer
    paid = await _pay(
        client,
        s,
        latte,
        1,
        [{"method": "gift_card", "amount": price, "gift_card_code": card["code"]}],
    )
    assert paid.status_code == 201, paid.text
    left = 5000 - price
    void = f"{CARDS}/{card['code']}/void"

    cashier = await _staff_auth(client, sms, s, "cashier")  # sells, cannot refund
    refused = await client.post(
        void, json={"reason": "طلب العميل", "method": "cash"}, headers=cashier
    )
    assert refused.status_code == 403
    blank = await client.post(void, json={"reason": "  ", "method": "cash"}, headers=s.auth)
    assert (blank.status_code, blank.json()["message"]) == (422, "اكتب سبب إلغاء البطاقة.")

    done = await client.post(void, json={"reason": "طلب العميل", "method": "cash"}, headers=s.auth)
    assert done.status_code == 200, done.text
    body = done.json()
    assert (body["status"], body["balance"], body["returned"]) == ("void", 0, left)
    report = (await client.get(f"/api/v1/shifts/{shift['id']}/report", headers=s.auth)).json()
    assert report["expected_cash"] == 10000 + 5000 - left

    twice = await client.post(void, json={"reason": "مرة ثانية", "method": "cash"}, headers=s.auth)
    assert (twice.status_code, twice.json()["message"]) == (409, "أُلغيت هذه البطاقة من قبل.")
    looked = (await client.get(f"{CARDS}/{card['code']}", headers=s.auth)).json()
    assert (looked["status"], looked["balance"]) == ("void", 0)
    pay = await _pay(
        client,
        s,
        latte,
        1,
        [{"method": "gift_card", "amount": price, "gift_card_code": card["code"]}],
    )
    assert (pay.status_code, pay.json()["message"]) == (422, "أُلغيت هذه البطاقة.")
    # A refund cannot put money back on a cancelled card.
    sale = paid.json()
    back = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "العميل أعاده",
            "method": "gift_card",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert (back.status_code, back.json()["message"]) == (422, "أُلغيت هذه البطاقة.")


async def test_a_card_refund_leaves_the_drawer_and_an_empty_card_cannot_be_cancelled(
    client: AsyncClient,
) -> None:
    a = await signup_tenant(client, name="مقهى أ لإلغاء البطاقات")
    b = await signup_tenant(client, name="مقهى ب لإلغاء البطاقات")
    latte = product(await catalog(client, a), "لاتيه")
    shift = await open_shift(client, a, float_=0)
    card = await _issue(client, a, amount=3000, paid="card")
    res = await client.post(
        f"{CARDS}/{card['code']}/void",
        json={"reason": "خطأ في المبلغ", "method": "card"},
        headers=a.auth,
    )
    assert (res.status_code, res.json()["returned"]) == (200, 3000)
    report = (await client.get(f"/api/v1/shifts/{shift['id']}/report", headers=a.auth)).json()
    assert report["expected_cash"] == 0

    used = await _issue(client, a, amount=latte["price"])
    await _pay(
        client,
        a,
        latte,
        1,
        [{"method": "gift_card", "amount": latte["price"], "gift_card_code": used["code"]}],
    )
    empty = await client.post(
        f"{CARDS}/{used['code']}/void",
        json={"reason": "طلب العميل", "method": "cash"},
        headers=a.auth,
    )
    assert (empty.status_code, empty.json()["message"]) == (422, "لا رصيد في هذه البطاقة لإرجاعه.")

    other = await client.post(
        f"{CARDS}/{card['code']}/void", json={"reason": "محاولة", "method": "cash"}, headers=b.auth
    )
    assert other.status_code == 404
