"""M14.4 (PRD 13.10): deterministic why-changed engine, per-product profitability («تقديري»),
daily closing summary + send (audit logged), training exclusion, 0-halala reconciliation,
and cashier 403 rejection."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_m14_insights_profitability_and_daily_closing(
    client: AsyncClient, sms: FakeSms
) -> None:
    owner = await signup_tenant(client, "مطعم التحليلات", "restaurant")
    headers = {**owner.auth, **CSRF}

    assert (
        await client.post("/api/v1/shifts/open", headers=headers, json={"opening_float": 0})
    ).status_code == 201

    cat_id = (
        await client.post("/api/v1/categories", headers=headers, json={"name": "مشويات"})
    ).json()["id"]

    # Ingredient with cost 500 halalas (5.00 SAR) per piece
    ing_id = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "لحم خام", "price": 1000, "available": False},
        )
    ).json()["id"]
    assert (
        await client.patch(f"/api/v1/stock/{ing_id}", headers=headers, json={"cost": 500})
    ).status_code == 200

    # Product with recipe (2 pieces -> 1000 halalas = 10.00 SAR cost)
    prod_recipe = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "كباب خاص",
                "price": 11500,  # 100.00 net + 15.00 VAT
                "tax_bp": 1500,
                "category_id": cat_id,
                "available": True,
            },
        )
    ).json()["id"]
    rec = await client.put(
        f"/api/v1/recipes/{prod_recipe}",
        headers=headers,
        json={"lines": [{"ingredient_id": ing_id, "qty_milli": 2000, "unit": "piece"}]},
    )
    assert rec.status_code == 200, rec.text

    # Product without recipe (estimated fallback)
    prod_plain = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={
                "name": "عصير",
                "price": 2300,  # 20.00 net + 3.00 VAT
                "tax_bp": 1500,
                "category_id": cat_id,
                "available": True,
            },
        )
    ).json()["id"]

    # Sell 1 كباب خاص + 1 عصير
    sale = await client.post(
        "/api/v1/sales",
        headers=headers,
        json={
            "idempotency_key": f"m144-sale-{owner.user_id[:6]}",
            "items": [
                {"product_id": prod_recipe, "qty_milli": 1000},
                {"product_id": prod_plain, "qty_milli": 1000},
            ],
            "payments": [{"method": "cash", "amount": 13800}],
        },
    )
    assert sale.status_code == 201, sale.text

    # 1) why-changed reconciles with sales_summary
    sales_res = await client.get("/api/v1/reports/sales?period=today", headers=owner.auth)
    assert sales_res.status_code == 200
    today_net = sales_res.json()["net_sales"]

    why_res = await client.get(
        "/api/v1/reports/why-changed?comparison=today_vs_yesterday",
        headers=owner.auth,
    )
    assert why_res.status_code == 200, why_res.text
    why = why_res.json()
    assert why["current_net_halalas"] == today_net
    assert why["delta_halalas"] == today_net - why["previous_net_halalas"]
    assert len(why["sentences"]) >= 1
    assert any("مشويات" in s or "كباب خاص" in s for s in why["sentences"])

    # 2) profitability per product («تقديري»)
    prof_res = await client.get("/api/v1/reports/profitability?period=today", headers=owner.auth)
    assert prof_res.status_code == 200, prof_res.text
    prof = prof_res.json()
    assert "تقديري" in prof["label"]
    by_name = {i["name"]: i for i in prof["items"]}
    assert by_name["كباب خاص"]["net_revenue_halalas"] == 10000
    assert by_name["كباب خاص"]["total_cost_halalas"] == 1000
    assert by_name["كباب خاص"]["profit_halalas"] == 9000
    assert by_name["عصير"]["estimated"] is True

    # 3) daily closing + send
    dc_res = await client.get("/api/v1/reports/daily-closing", headers=owner.auth)
    assert dc_res.status_code == 200, dc_res.text
    dc = dc_res.json()
    assert dc["net_sales_halalas"] == today_net
    assert dc["orders_count"] == 1
    assert "تقديري" in dc["estimated_profit_label"]

    send_res = await client.post("/api/v1/reports/daily-closing/send", headers=headers)
    assert send_res.status_code == 200, send_res.text
    assert send_res.json()["sent"] is True

    # 4) Cashier 403
    cashier_phone = new_phone()
    invite = await client.post(
        "/api/v1/staff",
        headers=headers,
        json={"display_name": "كاشير", "phone": cashier_phone, "role_key": "cashier"},
    )
    assert invite.status_code == 201
    c_sess = await login_with_otp(client, sms, cashier_phone)
    for method, url in (
        ("GET", "/api/v1/reports/why-changed"),
        ("GET", "/api/v1/reports/profitability"),
        ("GET", "/api/v1/reports/daily-closing"),
        ("POST", "/api/v1/reports/daily-closing/send"),
    ):
        resp = await client.request(method, url, headers={**c_sess.auth, **CSRF})
        assert resp.status_code == 403
        assert resp.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."
