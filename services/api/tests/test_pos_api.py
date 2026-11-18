"""Catalog, shifts, sales, receipts, refunds (PRD 13.2, 13.5, 18.2 #1/#14/#15)."""

from __future__ import annotations

import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.tenancy import tenant_connection
from tests.api_helpers import FakeSms, Session, login_with_otp, new_phone, signup_tenant


def key() -> str:
    return uuid.uuid4().hex


async def catalog(client: AsyncClient, s: Session) -> dict[str, Any]:
    res = await client.get("/api/v1/catalog", headers=s.auth)
    assert res.status_code == 200, res.text
    return res.json()


def product(cat: dict[str, Any], name: str) -> dict[str, Any]:
    return next(p for p in cat["products"] if p["name"] == name)


async def open_shift(client: AsyncClient, s: Session, float_: int = 10000) -> dict[str, Any]:
    res = await client.post("/api/v1/shifts/open", json={"opening_float": float_}, headers=s.auth)
    assert res.status_code == 201, res.text
    return res.json()


async def sell(
    client: AsyncClient,
    s: Session,
    items: list[dict[str, Any]],
    payments: list[dict[str, Any]],
    k: str | None = None,
) -> Any:
    return await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": k or key(),
            "order_type": "takeaway",
            "items": items,
            "payments": payments,
        },
        headers=s.auth,
    )


async def stock(client: AsyncClient, s: Session, product_id: str) -> int:
    res = await client.get(f"/api/v1/products/{product_id}/stock", headers=s.auth)
    return int(res.json()["qty_milli"])


async def test_signup_seeds_sample_catalog_and_samples_can_be_removed(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الكتالوج", business_type="cafe")
    cat = await catalog(client, s)
    assert [c["name"] for c in cat["categories"]][:2] == ["المشروبات الحارة", "المشروبات الباردة"]
    assert len(cat["products"]) == 14
    assert product(cat, "لاتيه")["price"] == 1600
    res = await client.post("/api/v1/products/delete-samples", headers=s.auth)
    assert res.status_code == 200 and res.json()["deleted"] == 14
    assert (await catalog(client, s))["products"] == []


async def test_sale_needs_an_open_shift(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى بلا صندوق", business_type="cafe")
    latte = product(await catalog(client, s), "لاتيه")
    res = await sell(
        client,
        s,
        [{"product_id": latte["id"], "qty_milli": 1000}],
        [{"method": "cash", "amount": 1600, "tendered": 2000}],
    )
    assert res.status_code == 409
    assert res.json() == {"code": "SHIFT_REQUIRED", "message": "افتح الصندوق أولًا لتبدأ البيع."}


async def test_cash_sale_issues_invoice_change_and_stock(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى البيع", business_type="cafe")
    cat = await catalog(client, s)
    latte, karak = product(cat, "لاتيه"), product(cat, "شاي كرك")
    await open_shift(client, s)
    res = await sell(
        client,
        s,
        [
            {"product_id": latte["id"], "qty_milli": 2000, "unit_price": 1},  # client price ignored
            {"product_id": karak["id"], "qty_milli": 1000},
        ],
        [{"method": "cash", "amount": 3700, "tendered": 5000}],
    )
    assert res.status_code == 201, res.text
    sale = res.json()
    assert (sale["net"], sale["vat"], sale["gross"]) == (3218, 482, 3700)
    assert sale["payments"][0]["change"] == 1300
    inv = sale["invoice"]
    assert inv["kind"] == "simplified" and inv["number"] == "000001"
    assert inv["seller"]["name"] == "مقهى البيع"
    assert [line["name"] for line in inv["lines"]] == ["لاتيه", "شاي كرك"]
    assert await stock(client, s, latte["id"]) == -2000


async def test_sale_is_idempotent(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التكرار", business_type="cafe")
    water = product(await catalog(client, s), "ماء")
    await open_shift(client, s)
    k = key()
    first = await sell(
        client,
        s,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 200}],
        k,
    )
    again = await sell(
        client,
        s,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 200}],
        k,
    )
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == first.json()["id"]
    assert again.json()["invoice"]["number"] == first.json()["invoice"]["number"]
    assert await stock(client, s, water["id"]) == -1000


async def test_payment_must_match_total(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الدفع", business_type="cafe")
    water = product(await catalog(client, s), "ماء")
    await open_shift(client, s)
    res = await sell(
        client,
        s,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 150}],
    )
    assert res.status_code == 422 and res.json()["code"] == "PAYMENT_MISMATCH"
    res = await sell(
        client,
        s,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "cash", "amount": 200, "tendered": 100}],
    )
    assert res.status_code == 422 and res.json()["code"] == "CASH_TENDERED_LOW"
    res = await sell(client, s, [], [{"method": "card", "amount": 0}])
    assert res.status_code == 422


async def test_split_payment(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التقسيم", business_type="cafe")
    cake = product(await catalog(client, s), "تشيز كيك")
    await open_shift(client, s)
    res = await sell(
        client,
        s,
        [{"product_id": cake["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 1200}, {"method": "cash", "amount": 1000, "tendered": 1000}],
    )
    assert res.status_code == 201 and len(res.json()["payments"]) == 2


async def test_invoices_are_immutable_in_the_database(
    client: AsyncClient, app_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="مقهى الثبات", business_type="cafe")
    water = product(await catalog(client, s), "ماء")
    await open_shift(client, s)
    await sell(
        client,
        s,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 200}],
    )
    for stmt in ("update invoices set gross = 1", "delete from invoices"):
        try:
            async with tenant_connection(app_engine, uuid.UUID(s.tenant_id)) as conn:
                await conn.execute(text(stmt))
        except DBAPIError as exc:
            assert "permission denied" in str(exc)
        else:  # pragma: no cover
            raise AssertionError(f"{stmt} must be denied")


async def test_partial_refund_issues_credit_note_and_returns_stock(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الاسترجاع", business_type="cafe")
    latte = product(await catalog(client, s), "لاتيه")
    await open_shift(client, s)
    sale = (
        await sell(
            client,
            s,
            [{"product_id": latte["id"], "qty_milli": 3000}],
            [{"method": "cash", "amount": 4800, "tendered": 5000}],
        )
    ).json()
    item_id = sale["items"][0]["id"]
    res = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "طلب خاطئ",
            "method": "cash",
            "items": [{"order_item_id": item_id, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    refund = res.json()
    note = refund["credit_note"]
    assert note["kind"] == "credit_note" and note["original_invoice_id"] == sale["invoice"]["id"]
    assert note["number"] == "000002" and note["gross"] == 1600
    assert await stock(client, s, latte["id"]) == -2000
    order = (await client.get(f"/api/v1/sales/{sale['id']}", headers=s.auth)).json()
    assert order["status"] == "partially_refunded"
    over = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "زيادة",
            "method": "cash",
            "items": [{"order_item_id": item_id, "qty_milli": 3000}],
        },
        headers=s.auth,
    )
    assert over.status_code == 422 and over.json()["message"] == "الكمية المسترجعة أكبر من المتبقي."


async def test_shift_close_computes_expected_cash_and_variance(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الوردية", business_type="cafe")
    cat = await catalog(client, s)
    shift = await open_shift(client, s, float_=10000)
    assert (
        await client.post("/api/v1/shifts/open", json={"opening_float": 0}, headers=s.auth)
    ).status_code == 409
    await sell(
        client,
        s,
        [{"product_id": product(cat, "لاتيه")["id"], "qty_milli": 1000}],
        [{"method": "cash", "amount": 1600, "tendered": 2000}],
    )
    await sell(
        client,
        s,
        [{"product_id": product(cat, "ماء")["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 200}],
    )
    res = await client.post(
        f"/api/v1/shifts/{shift['id']}/cash",
        json={"kind": "out", "amount": 500, "reason": "شراء ثلج"},
        headers=s.auth,
    )
    assert res.status_code == 201
    # Expected cash: 100.00 float + 16.00 cash sales - 5.00 paid out = 111.00
    res = await client.post(
        f"/api/v1/shifts/{shift['id']}/close",
        json={"denominations": {"10000": 1, "500": 2}},
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    report = res.json()
    assert (report["expected_cash"], report["counted_cash"], report["variance"]) == (
        11100,
        11000,
        -100,
    )
    assert report["sales_count"] == 2
    assert report["by_method"] == {"cash": 1600, "card": 200}
    assert (
        await sell(
            client,
            s,
            [{"product_id": product(cat, "ماء")["id"], "qty_milli": 1000}],
            [{"method": "card", "amount": 200}],
        )
    ).status_code == 409


async def test_cashier_can_sell_but_not_refund(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, name="مقهى الأدوار", business_type="cafe")
    water = product(await catalog(client, owner), "ماء")
    phone = new_phone()
    await client.post(
        "/api/v1/staff",
        json={"phone": phone, "display_name": "ريم", "role_key": "cashier"},
        headers=owner.auth,
    )
    staff = await login_with_otp(client, sms, phone)
    token = (
        await client.post(
            "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=staff.auth
        )
    ).json()["access_token"]
    cashier = Session(token, staff.refresh_cookie, staff.user_id, owner.tenant_id)
    await open_shift(client, cashier)
    sale = (
        await sell(
            client,
            cashier,
            [{"product_id": water["id"], "qty_milli": 1000}],
            [{"method": "card", "amount": 200}],
        )
    ).json()
    res = await client.post(
        f"/api/v1/sales/{sale['id']}/refund",
        json={
            "reason": "x",
            "method": "card",
            "items": [{"order_item_id": sale["items"][0]["id"], "qty_milli": 1000}],
        },
        headers=cashier.auth,
    )
    assert res.status_code == 403
    assert (
        await client.post(
            "/api/v1/products", json={"name": "جديد", "price": 100}, headers=cashier.auth
        )
    ).status_code == 403


async def test_other_tenant_cannot_read_a_sale(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مقهى س", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ص", business_type="cafe")
    water = product(await catalog(client, a), "ماء")
    await open_shift(client, a)
    sale = (
        await sell(
            client,
            a,
            [{"product_id": water["id"], "qty_milli": 1000}],
            [{"method": "card", "amount": 200}],
        )
    ).json()
    assert (await client.get(f"/api/v1/sales/{sale['id']}", headers=b.auth)).status_code == 404
    res = await sell(
        client,
        b,
        [{"product_id": water["id"], "qty_milli": 1000}],
        [{"method": "card", "amount": 200}],
    )
    assert res.status_code in (404, 409)  # another tenant's product is invisible


async def test_offline_sale_keeps_its_time_and_is_bounded(client: AsyncClient) -> None:
    from datetime import UTC, datetime, timedelta

    s = await signup_tenant(client, name="مقهى بلا إنترنت", business_type="cafe")
    water = product(await catalog(client, s), "ماء")
    await open_shift(client, s)
    when = (datetime.now(UTC) - timedelta(minutes=42)).replace(microsecond=0)
    body = {
        "idempotency_key": key(),
        "items": [{"product_id": water["id"], "qty_milli": 1000}],
        "payments": [{"method": "card", "amount": 200}],
        "occurred_at": when.isoformat(),
    }
    res = await client.post("/api/v1/sales", json=body, headers=s.auth)
    assert res.status_code == 201, res.text
    assert datetime.fromisoformat(res.json()["created_at"]) == when
    for bad in (datetime.now(UTC) + timedelta(hours=1), datetime.now(UTC) - timedelta(days=8)):
        res = await client.post(
            "/api/v1/sales",
            json={**body, "idempotency_key": key(), "occurred_at": bad.isoformat()},
            headers=s.auth,
        )
        assert res.status_code == 422
        assert res.json()["code"] == "BAD_SALE_TIME"
