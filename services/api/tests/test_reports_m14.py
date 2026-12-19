"""M14.2 (PRD 13.10): sales breakdown, VAT return, simplified P&L (with «تقديري»),
0-halala reconciliation across all reports, CSV (BOM + formula guard), Arabic RTL PDF,
and cashier 403 rejection."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.reports.service import riyadh_today
from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_reports_m14_reconciliation_exports_and_permissions(
    client: AsyncClient, sms: FakeSms
) -> None:
    owner = await signup_tenant(client, "مطعم التقارير", "restaurant")
    headers = {**owner.auth, **CSRF}

    # Open shift and create product + category
    assert (
        await client.post("/api/v1/shifts/open", headers=headers, json={"opening_float": 0})
    ).status_code == 201
    cat_id = (
        await client.post("/api/v1/categories", headers=headers, json={"name": "مشويات"})
    ).json()["id"]
    prod_id = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "كباب",
                "price": 11500,  # 115.00 SAR tax-inclusive (100.00 net + 15.00 VAT)
                "tax_bp": 1500,
                "category_id": cat_id,
                "available": True,
            },
        )
    ).json()["id"]

    # Sell 2 units via cash, then 1 training sale (must be excluded)
    sale = await client.post(
        "/api/v1/sales",
        headers=headers,
        json={
            "idempotency_key": "m14-sale-0001",
            "items": [{"product_id": prod_id, "qty_milli": 2000}],
            "payments": [{"method": "cash", "amount": 23000}],
        },
    )
    assert sale.status_code == 201, sale.text

    training_sale = await client.post(
        "/api/v1/sales",
        headers=headers,
        json={
            "idempotency_key": f"m14-train-{owner.user_id[:6]}",
            "training": True,
            "items": [{"product_id": prod_id, "qty_milli": 1000}],
            "payments": [{"method": "cash", "amount": 11500}],
        },
    )
    assert training_sale.status_code == 201, training_sale.text

    # Add an expense with formula-like title to test CSV formula-injection guard + VAT input
    exp = await client.post(
        "/api/v1/expenses",
        headers=headers,
        json={
            "category": "rent",
            "title": "=SUM(A1:A2) إيجار",
            "amount_halalas": 5750,
            "vat_halalas": 750,
            "expense_date": riyadh_today().isoformat(),
        },
    )
    assert exp.status_code == 201, exp.text

    # 1) Sales summary & breakdown must match to the exact halala
    s_res = await client.get("/api/v1/reports/sales?period=today", headers=owner.auth)
    assert s_res.status_code == 200, s_res.text
    s_data = s_res.json()

    bd_res = await client.get("/api/v1/reports/sales/breakdown?period=today", headers=owner.auth)
    assert bd_res.status_code == 200, bd_res.text
    bd = bd_res.json()

    assert bd["gross_halalas"] == s_data["gross"]
    assert bd["refunds_halalas"] == s_data["refunds"]
    assert bd["net_sales_halalas"] == s_data["net_sales"]
    assert sum(p["amount_halalas"] for p in bd["by_payment_method"]) == bd["gross_halalas"]
    assert sum(c["amount_halalas"] for c in bd["by_channel"]) == bd["gross_halalas"]
    assert sum(b["amount_halalas"] for b in bd["by_branch"]) == bd["gross_halalas"]

    # 2) VAT return must reconcile with sales breakdown & expenses input VAT
    vat_res = await client.get("/api/v1/reports/vat?period=today", headers=owner.auth)
    assert vat_res.status_code == 200, vat_res.text
    vat = vat_res.json()
    assert vat["standard_sales_vat_halalas"] == bd["vat_halalas"]
    assert vat["input_vat_halalas"] == 750
    assert vat["net_vat_due_halalas"] == vat["net_output_vat_halalas"] - 750

    # 3) P&L must reconcile and label estimated profit with «تقديري»
    pnl_res = await client.get("/api/v1/reports/pnl?period=today", headers=owner.auth)
    assert pnl_res.status_code == 200, pnl_res.text
    pnl = pnl_res.json()
    assert "تقديري" in pnl["net_profit_label"]
    assert (
        pnl["net_sales_ex_vat_halalas"]
        == vat["standard_sales_net_halalas"]
        + vat["zero_sales_net_halalas"]
        - vat["refunds_net_halalas"]
    )
    assert pnl["total_expenses_halalas"] == 5750

    # 4) CSV export (UTF-8 BOM + formula guard) and Arabic PDF export
    for ds in ("sales", "vat", "expenses", "pnl"):
        csv_res = await client.get(
            f"/api/v1/reports/export?dataset={ds}&format=csv&period=today",
            headers=owner.auth,
        )
        assert csv_res.status_code == 200, csv_res.text
        assert csv_res.content.startswith(b"\xef\xbb\xbf")
        if ds == "expenses":
            text_body = csv_res.content.decode("utf-8-sig")
            assert "'=SUM(A1:A2)" in text_body

        pdf_res = await client.get(
            f"/api/v1/reports/export?dataset={ds}&format=pdf&period=today",
            headers=owner.auth,
        )
        assert pdf_res.status_code == 200, pdf_res.text
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert pdf_res.content.startswith(b"%PDF-")
        assert len(pdf_res.content) > 1000

    # 5) Cashier rejected with 403 on all new report endpoints
    cashier_phone = new_phone()
    invite = await client.post(
        "/api/v1/staff",
        headers=headers,
        json={"display_name": "كاشير", "phone": cashier_phone, "role_key": "cashier"},
    )
    assert invite.status_code == 201
    c_sess = await login_with_otp(client, sms, cashier_phone)
    for url in (
        "/api/v1/reports/sales/breakdown?period=today",
        "/api/v1/reports/vat?period=today",
        "/api/v1/reports/pnl?period=today",
        "/api/v1/reports/export?dataset=sales&format=csv&period=today",
    ):
        denied = await client.get(url, headers=c_sess.auth)
        assert denied.status_code == 403
        assert denied.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."
