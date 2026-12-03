"""M10.4 (PRD 13.2, 18.2 path 6): pay a table's order at the cashier — all of it, split equally
(several payments on one invoice), or by items (one invoice per person). Lines keep the prices
the table ordered at. When nothing is left to pay the order closes and the table is free."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import catalog, key, open_shift, product

P = "/api/v1/data/products"


async def _table_order(client: AsyncClient, s: Session, *names: str) -> dict[str, Any]:
    cat = await catalog(client, s)
    table = (await client.get("/api/v1/tables", headers=s.auth)).json()["items"][0]
    items = [{"product_id": product(cat, n)["id"], "qty_milli": 1000} for n in names]
    res = await client.post(
        "/api/v1/tickets", json={"table_id": table["id"], "items": items}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _pay(
    client: AsyncClient,
    s: Session,
    ticket: str,
    amounts: list[int],
    item_ids: list[str] | None = None,
) -> Any:
    body: dict[str, Any] = {
        "idempotency_key": key(),
        "items": [],
        "payments": [{"method": "card", "amount": a} for a in amounts],
        "ticket_id": ticket,
    }
    if item_ids is not None:
        body["ticket_items"] = item_ids
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


async def _table_status(client: AsyncClient, s: Session) -> str:
    return str((await client.get("/api/v1/tables", headers=s.auth)).json()["items"][0]["status"])


async def test_pay_all_at_the_prices_ordered(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الدفع", business_type="restaurant")
    await open_shift(client, s)
    ticket = await _table_order(client, s, "كباب لحم", "لبن")
    kebab = product(await catalog(client, s), "كباب لحم")
    # The price changes after the table ordered: the bill keeps the old price.
    await client.patch(f"{P}/{kebab['id']}", json={"data": {"price": 9900}}, headers=s.auth)
    sale = await _pay(client, s, ticket["id"], [ticket["total"]])
    assert sale.status_code == 201, sale.text
    assert [(i["name"], i["gross"]) for i in sale.json()["items"]] == [
        (i["name"], i["gross"]) for i in ticket["items"]
    ]
    got = (await client.get(f"/api/v1/tickets/{ticket['id']}", headers=s.auth)).json()
    assert got["status"] == "paid"
    assert await _table_status(client, s) == "free"
    again = await _pay(client, s, ticket["id"], [ticket["total"]])
    assert (again.status_code, again.json()["message"]) == (409, "دُفعت هذه العملية من قبل.")


async def test_split_by_items_then_equally(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم التقسيم", business_type="restaurant")
    await open_shift(client, s)
    ticket = await _table_order(client, s, "كباب لحم", "مندي لحم", "حمص")
    kebab, mandi, hummus = ticket["items"]
    first = await _pay(client, s, ticket["id"], [kebab["gross"]], [kebab["id"]])
    assert first.status_code == 201, first.text
    assert [i["name"] for i in first.json()["items"]] == ["كباب لحم"]
    assert await _table_status(client, s) == "busy"
    paid_twice = await _pay(client, s, ticket["id"], [kebab["gross"]], [kebab["id"]])
    assert paid_twice.status_code == 409

    rest = mandi["gross"] + hummus["gross"]
    half = rest // 2
    wrong = await _pay(client, s, ticket["id"], [half, half - 100])
    assert (wrong.status_code, wrong.json()["code"]) == (422, "PAYMENT_MISMATCH")
    equal = await _pay(client, s, ticket["id"], [rest - half, half])  # the rest, by two people
    assert equal.status_code == 201, equal.text
    assert len(equal.json()["payments"]) == 2
    assert {i["name"] for i in equal.json()["items"]} == {"مندي لحم", "حمص"}
    assert await _table_status(client, s) == "free"


async def test_other_shops_cannot_pay_a_ticket(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مطعم أ", business_type="restaurant")
    b = await signup_tenant(client, name="مطعم ب", business_type="restaurant")
    await open_shift(client, a)
    await open_shift(client, b)
    ticket = await _table_order(client, a, "حمص")
    res = await _pay(client, b, ticket["id"], [ticket["total"]])
    assert res.status_code == 404


async def test_the_order_shows_what_is_left_to_pay(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم المتبقي", business_type="restaurant")
    await open_shift(client, s)
    ticket = await _table_order(client, s, "كباب لحم", "حمص")
    assert ticket["due"] == ticket["total"] and not any(i["paid"] for i in ticket["items"])
    kebab = ticket["items"][0]
    await _pay(client, s, ticket["id"], [kebab["gross"]], [kebab["id"]])
    got = (await client.get(f"/api/v1/tickets/{ticket['id']}", headers=s.auth)).json()
    assert [i["paid"] for i in got["items"]] == [True, False]
    assert got["due"] == ticket["total"] - kebab["gross"]
