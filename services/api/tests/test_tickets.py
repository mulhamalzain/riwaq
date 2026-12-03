"""M10.1 (PRD 13.8, 18.2 path 6): a restaurant takes a dine-in order on a table. The order stays
open while items are added in rounds, the table shows «مشغولة» then «تنتظر الحساب», and only one
open order may sit on a table. Amounts are computed by the server."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import catalog, open_shift, product

TABLES = "/api/v1/tables"
TICKETS = "/api/v1/tickets"


async def _tables(client: AsyncClient, s: Session) -> list[dict[str, Any]]:
    res = await client.get(TABLES, headers=s.auth)
    assert res.status_code == 200, res.text
    return list(res.json()["items"])


async def _restaurant(client: AsyncClient, name: str) -> tuple[Session, dict[str, Any]]:
    s = await signup_tenant(client, name=name, business_type="restaurant")
    await open_shift(client, s)
    return s, await catalog(client, s)


async def test_restaurant_starts_with_free_tables(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الطاولات", business_type="restaurant")
    tables = await _tables(client, s)
    assert [t["name"] for t in tables] == [f"طاولة {n}" for n in range(1, 7)]
    assert {t["section"] for t in tables} == {"الصالة"} and {t["status"] for t in tables} == {
        "free"
    }
    res = await client.post(
        TABLES,
        json={"name": "طاولة العائلة", "seats": 8, "section": "قسم العائلات"},
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    assert len(await _tables(client, s)) == 7


async def test_ticket_on_a_table_in_rounds_then_bill(client: AsyncClient) -> None:
    s, cat = await _restaurant(client, "مطعم الطلب")
    table = (await _tables(client, s))[0]
    kebab, rice = product(cat, "كباب لحم"), product(cat, "كبسة دجاج")
    res = await client.post(
        TICKETS,
        json={
            "table_id": table["id"],
            "items": [{"product_id": kebab["id"], "qty_milli": 2000, "note": "بدون بصل"}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    ticket = res.json()
    assert ticket["status"] == "open" and ticket["number"] == 1
    assert [(i["name"], i["round"], i["kitchen_status"], i["note"]) for i in ticket["items"]] == [
        ("كباب لحم", 1, "new", "بدون بصل")
    ]
    assert ticket["total"] == kebab["price"] * 2
    assert (await _tables(client, s))[0]["status"] == "busy"

    again = await client.post(
        TICKETS,
        json={"table_id": table["id"], "items": [{"product_id": rice["id"], "qty_milli": 1000}]},
        headers=s.auth,
    )
    assert (again.status_code, again.json()["message"]) == (
        409,
        "على هذه الطاولة طلب مفتوح. أضف إليه.",
    )

    more = await client.post(
        f"{TICKETS}/{ticket['id']}/items",
        json={"items": [{"product_id": rice["id"], "qty_milli": 1000}]},
        headers=s.auth,
    )
    assert more.status_code == 200, more.text
    assert [i["round"] for i in more.json()["items"]] == [1, 2]
    assert more.json()["total"] == kebab["price"] * 2 + rice["price"]

    bill = await client.post(f"{TICKETS}/{ticket['id']}/bill", headers=s.auth)
    assert bill.status_code == 200, bill.text
    assert (await _tables(client, s))[0]["status"] == "bill"
    opened = (await client.get(TICKETS, headers=s.auth)).json()["items"]
    assert [t["id"] for t in opened] == [ticket["id"]]


async def test_ticket_rules(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم القواعد", business_type="restaurant")
    cat = await catalog(client, s)
    kebab = product(cat, "كباب لحم")
    table = (await _tables(client, s))[0]
    body = {"table_id": table["id"], "items": [{"product_id": kebab["id"], "qty_milli": 1000}]}
    no_shift = await client.post(TICKETS, json=body, headers=s.auth)
    assert no_shift.status_code == 409  # the drawer opens first, as for any sale
    await open_shift(client, s)
    half = {**body, "items": [{"product_id": kebab["id"], "qty_milli": 500}]}
    assert (await client.post(TICKETS, json=half, headers=s.auth)).status_code == 422


async def test_other_shops_cannot_see_or_use_tickets(client: AsyncClient) -> None:
    a, cat = await _restaurant(client, "مطعم أ")
    b, _ = await _restaurant(client, "مطعم ب")
    table = (await _tables(client, a))[0]
    kebab = product(cat, "كباب لحم")
    ticket = (
        await client.post(
            TICKETS,
            json={
                "table_id": table["id"],
                "items": [{"product_id": kebab["id"], "qty_milli": 1000}],
            },
            headers=a.auth,
        )
    ).json()
    assert (await client.get(f"{TICKETS}/{ticket['id']}", headers=b.auth)).status_code == 404
    other = await client.post(
        TICKETS,
        json={"table_id": table["id"], "items": [{"product_id": kebab["id"], "qty_milli": 1000}]},
        headers=b.auth,
    )
    assert other.status_code == 404


async def test_me_says_whether_the_shop_seats_customers(client: AsyncClient) -> None:
    rest = await signup_tenant(client, name="مطعم المقاعد", business_type="restaurant")
    shop = await signup_tenant(client, name="بقالة بلا طاولات", business_type="grocery")
    assert (await client.get("/api/v1/me", headers=rest.auth)).json()["profile"]["tables"] is True
    assert (await client.get("/api/v1/me", headers=shop.auth)).json()["profile"]["tables"] is False
