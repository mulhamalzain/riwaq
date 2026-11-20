"""M8.5: read-only report tools used by the sales report API and by the assistant. Numbers
come only from server functions; the assistant answer must equal the report literally."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient

from app.reports.service import period_bounds
from tests.api_helpers import FakeSms, Session, login_with_otp, new_phone, signup_tenant


def money(h: int) -> str:
    return f"{h // 100}.{h % 100:02d} ر.س"


async def _sell(client: AsyncClient, s: Session, name: str, qty: int = 1) -> int:
    cat = (await client.get("/api/v1/catalog", headers=s.auth)).json()
    product = next(p for p in cat["products"] if p["name"] == name)
    shift = await client.get("/api/v1/shifts/current", headers=s.auth)
    if shift.status_code != 200 or not shift.json().get("shift"):
        await client.post("/api/v1/shifts/open", json={"opening_float": 0}, headers=s.auth)
    res = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": secrets.token_hex(8),
            "order_type": "takeaway",
            "items": [{"product_id": product["id"], "qty_milli": qty * 1000}],
            "payments": [{"method": "card", "amount": product["price"] * qty}],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    return int(res.json()["gross"])


async def _ask(client: AsyncClient, s: Session, text: str) -> dict[str, Any]:
    res = await client.post("/api/v1/ai/propose", json={"text": text}, headers=s.auth)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


# ------------------------------------------------------------------ periods


def test_periods_use_riyadh_time() -> None:
    now = datetime(2026, 11, 20, 22, 30, tzinfo=UTC)  # 21/11 01:30 in Riyadh
    start, end, label = period_bounds("today", now)
    assert label == "اليوم (21/11/2026)"
    assert start == datetime(2026, 11, 20, 21, 0, tzinfo=UTC)
    assert end == datetime(2026, 11, 21, 21, 0, tzinfo=UTC)
    _, _, yesterday = period_bounds("yesterday", now)
    assert yesterday == "أمس (20/11/2026)"
    s, e, week = period_bounds("this_week", now)  # week starts Sunday
    assert week == "هذا الأسبوع (15/11/2026 - 21/11/2026)"
    assert s == datetime(2026, 11, 14, 21, 0, tzinfo=UTC)


# ------------------------------------------------- report == assistant answer


async def test_assistant_today_equals_sales_report_literally(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى التقرير", business_type="cafe")
    total = await _sell(client, s, "ماء", 3) + await _sell(client, s, "لاتيه")
    report = (await client.get("/api/v1/reports/sales?period=today", headers=s.auth)).json()
    assert report["gross"] == total and report["orders_count"] == 2
    answer = await _ask(client, s, "كم بعت اليوم؟")
    assert answer["kind"] == "report"
    assert answer["lines"][0] == f"صافي المبيعات {report['label']}: {money(report['net_sales'])}."
    assert answer["lines"][1] == f"عدد العمليات: {report['orders_count']}."
    assert answer["lines"][-1] == f"المصدر: تقرير المبيعات {report['label']}"
    assert report["source"] == answer["lines"][-1]


async def test_reports_are_isolated_between_shops(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مقهى أ٢", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ب٢", business_type="cafe")
    await _sell(client, a, "ماء")
    report = (await client.get("/api/v1/reports/sales?period=today", headers=b.auth)).json()
    assert report["orders_count"] == 0 and report["gross"] == 0


async def test_unknown_branch_is_refused(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الفرع", business_type="cafe")
    res = await client.get(
        "/api/v1/reports/sales?period=today&branch_id=00000000-0000-7000-8000-000000000001",
        headers=s.auth,
    )
    assert res.status_code == 404


async def test_top_products_and_low_stock_answers(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الأكثر", business_type="cafe")
    await _sell(client, s, "ماء", 4)
    await _sell(client, s, "لاتيه")
    top = await _ask(client, s, "وش أكثر منتج يبيع؟")
    assert top["kind"] == "report"
    assert top["lines"][1].startswith("1. ماء: 4")
    assert top["lines"][-1].startswith("المصدر: تقرير المبيعات ")
    low = await _ask(client, s, "أي منتجات قربت تخلص؟")
    assert low["kind"] == "report"
    assert low["lines"][-1].startswith("المصدر: تقرير المخزون ")


# ---------------------------------------------------------------- permissions


async def _staff(client: AsyncClient, sms: FakeSms, owner: Session, role_key: str) -> Session:
    phone = new_phone()
    res = await client.post(
        "/api/v1/staff",
        json={"phone": phone, "display_name": "موظف", "role_key": role_key},
        headers=owner.auth,
    )
    assert res.status_code == 201, res.text
    staff = await login_with_otp(client, sms, phone)
    token = (
        await client.post(
            "/api/v1/auth/select-tenant", json={"tenant_id": owner.tenant_id}, headers=staff.auth
        )
    ).json()["access_token"]
    return Session(token, staff.refresh_cookie, staff.user_id, owner.tenant_id)


async def test_cashier_cannot_read_sales_report(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, name="مقهى الكاشير", business_type="cafe")
    cashier = await _staff(client, sms, owner, "cashier")
    res = await client.get("/api/v1/reports/sales?period=today", headers=cashier.auth)
    assert res.status_code == 403
    assert (await _ask_status(client, cashier)) == 403  # no ai.use either


async def _ask_status(client: AsyncClient, s: Session) -> int:
    res = await client.post("/api/v1/ai/propose", json={"text": "كم بعت اليوم؟"}, headers=s.auth)
    return res.status_code


async def test_assistant_refuses_money_without_financial_permission(
    client: AsyncClient, sms: FakeSms
) -> None:
    owner = await signup_tenant(client, name="مقهى الصلاحية", business_type="cafe")
    role = await client.post(
        "/api/v1/roles",
        json={"key": "helper", "name": "مساعد", "permissions": ["ai.use", "inventory.view"]},
        headers=owner.auth,
    )
    assert role.status_code == 201, role.text
    helper = await _staff(client, sms, owner, "helper")
    answer = await _ask(client, helper, "كم بعت اليوم؟")
    assert answer == {"kind": "refusal", "message": "لا تملك صلاحية عرض التقارير المالية."}
    low = await _ask(client, helper, "أي منتجات قربت تخلص؟")  # quantities only: allowed
    assert low["kind"] == "report"
