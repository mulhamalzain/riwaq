"""M12.5b (owner batch 2026-12-15): no points on the «آجل» part of a sale until it is paid. A sale
paid partly in cash and partly on credit earns points on the cash part only; each payment of the
credit book then earns the points of what was paid, at the program's rate at that moment."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_credit_ledger import CUSTOMERS, _customer
from tests.test_loyalty import _points, _sale, _turn_on
from tests.test_pos_api import open_shift


async def test_the_credit_part_earns_points_only_when_it_is_paid(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة نقاط الآجل", business_type="grocery")
    await _turn_on(client, s, points_per_riyal=1)
    await open_shift(client, s)
    customer = await _customer(client, s)
    # 5 x 6.00 = 30.00: 10.00 in cash now, 20.00 on credit.
    mixed = await _sale(client, s, customer, [
        {"method": "cash", "amount": 1000}, {"method": "credit", "amount": 2000},
    ], qty=5)  # fmt: skip
    assert mixed.status_code == 201, mixed.text
    assert (await _points(client, s, customer))["balance"] == 10

    pay = f"{CUSTOMERS}/{customer}/credit-payments"
    part = await client.post(pay, json={"amount": 1500, "method": "cash"}, headers=s.auth)
    assert part.status_code == 201, part.text
    assert (await _points(client, s, customer))["balance"] == 25
    rest = await client.post(pay, json={"amount": 500, "method": "card"}, headers=s.auth)
    assert rest.status_code == 201, rest.text
    assert (await _points(client, s, customer))["balance"] == 30

    # All on credit: nothing until it is paid.
    owed = await _sale(client, s, customer, [{"method": "credit", "amount": 1200}], qty=2)
    assert owed.status_code == 201, owed.text
    assert (await _points(client, s, customer))["balance"] == 30


async def test_paying_credit_earns_nothing_while_points_are_off(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة بلا نقاط", business_type="grocery")
    await open_shift(client, s)
    customer = await _customer(client, s)
    owed = await _sale(client, s, customer, [{"method": "credit", "amount": 1200}], qty=2)
    assert owed.status_code == 201, owed.text
    pay = f"{CUSTOMERS}/{customer}/credit-payments"
    paid = await client.post(pay, json={"amount": 1200, "method": "cash"}, headers=s.auth)
    assert paid.status_code == 201, paid.text
    assert (await _points(client, s, customer))["balance"] == 0
