"""M9.5c (PRD 13.9, 18.2 path 5): the grocery's credit book («دفتر الآجل»). A sale «آجل» needs a
customer and adds to what they owe; a payment or a refund takes it down; the statement lists every
movement with a running balance. The ledger is append-only and per shop."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import Session, signup_tenant
from tests.test_pos_api import catalog, key, open_shift, product

CUSTOMERS = "/api/v1/data/customers"


async def _customer(client: AsyncClient, s: Session, name: str = "أبو فهد") -> str:
    res = await client.post(
        CUSTOMERS, json={"data": {"name": name, "phone": "0551234567"}}, headers=s.auth
    )
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


async def _credit_sale(client: AsyncClient, s: Session, customer: str | None, qty: int = 2) -> Any:
    milk = product(await catalog(client, s), "حليب لتر")  # 6.00
    body: dict[str, Any] = {
        "idempotency_key": key(),
        "items": [{"product_id": milk["id"], "qty_milli": qty * 1000}],
        "payments": [{"method": "credit", "amount": qty * 600}],
    }
    if customer:
        body["customer_id"] = customer
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


async def _statement(client: AsyncClient, s: Session, customer: str) -> dict[str, Any]:
    res = await client.get(f"{CUSTOMERS}/{customer}/statement", headers=s.auth)
    assert res.status_code == 200, res.text
    return dict(res.json())


async def test_credit_sale_needs_a_customer(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الآجل", business_type="grocery")
    await open_shift(client, s)
    res = await _credit_sale(client, s, None)
    assert (res.status_code, res.json()["message"]) == (422, "اختر العميل للبيع بالآجل.")


async def test_credit_is_off_unless_the_shop_turns_it_on(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الآجل", business_type="cafe")
    await open_shift(client, s)
    customer = await _customer(client, s)
    water = product(await catalog(client, s), "ماء")
    res = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": water["id"], "qty_milli": 1000}],
            "payments": [{"method": "credit", "amount": water["price"]}],
            "customer_id": customer,
        },
        headers=s.auth,
    )
    assert res.status_code == 422
    assert res.json()["message"] == "البيع بالآجل غير مفعّل. فعّله من المصمّم."


async def test_sale_payment_refund_and_statement(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الكشف", business_type="grocery")
    shift = await open_shift(client, s)
    customer = await _customer(client, s)
    sale = await _credit_sale(client, s, customer, qty=5)  # 30.00
    assert sale.status_code == 201, sale.text
    assert (await _statement(client, s, customer))["balance"] == 3000

    # A payment cannot be more than what is owed; cash goes into the open drawer.
    pay = f"{CUSTOMERS}/{customer}/credit-payments"
    res = await client.post(pay, json={"amount": 5000, "method": "cash"}, headers=s.auth)
    assert (res.status_code, res.json()["message"]) == (422, "المبلغ أكبر من الرصيد المستحق.")
    res = await client.post(pay, json={"amount": 1000, "method": "cash"}, headers=s.auth)
    assert res.status_code == 201, res.text
    report = (await client.get(f"/api/v1/shifts/{shift['id']}/report", headers=s.auth)).json()
    assert report["cash_in"] == 1000
    res = await client.post(pay, json={"amount": 500, "method": "card"}, headers=s.auth)
    assert res.status_code == 201, res.text

    # Returning one milk of a credit sale takes it off the balance.
    item = sale.json()["items"][0]["id"]
    res = await client.post(
        f"/api/v1/sales/{sale.json()['id']}/refund",
        json={
            "reason": "تالف",
            "method": "credit",
            "items": [{"order_item_id": item, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text

    st = await _statement(client, s, customer)
    assert st["customer"]["name"] == "أبو فهد"
    assert [(r["kind"], r["debit"], r["credit"], r["balance"]) for r in st["lines"]] == [
        ("sale", 3000, 0, 3000),
        ("payment", 0, 1000, 2000),
        ("payment", 0, 500, 1500),
        ("refund", 0, 600, 900),
    ]
    assert st["balance"] == 900
    listed = (await client.get(CUSTOMERS, headers=s.auth)).json()["items"]
    assert next(c for c in listed if c["id"] == customer)["balance"] == 900


async def test_refund_to_credit_needs_a_credit_customer(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الاسترجاع", business_type="grocery")
    await open_shift(client, s)
    milk = product(await catalog(client, s), "حليب لتر")
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": milk["id"], "qty_milli": 1000}],
            "payments": [{"method": "card", "amount": 600}],
        },
        headers=s.auth,
    )
    res = await client.post(
        f"/api/v1/sales/{sale.json()['id']}/refund",
        json={
            "reason": "خطأ",
            "method": "credit",
            "items": [{"order_item_id": sale.json()["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert (res.status_code, res.json()["message"]) == (422, "اختر العميل للبيع بالآجل.")


async def test_other_shops_cannot_see_the_statement(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    customer = await _customer(client, a)
    res = await client.get(f"{CUSTOMERS}/{customer}/statement", headers=b.auth)
    assert res.status_code == 404
    res = await client.post(
        f"{CUSTOMERS}/{customer}/credit-payments",
        json={"amount": 100, "method": "card"},
        headers=b.auth,
    )
    assert res.status_code == 404


async def test_the_ledger_is_append_only(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "select privilege_type from information_schema.role_table_grants "
                    "where table_name='credit_ledger' and grantee=current_user"
                )
            )
        ).all()
    assert {r[0] for r in rows} == {"SELECT", "INSERT"}
