"""M14.6 (PRD 13.10): staff performance + optional commission, shifts/cash drawers,
discounts & refunds, report schedules (0039_report_schedules, RLS, run-now),
and cashier 403 rejection."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.api_helpers import CSRF, FakeSms, login_with_otp, new_phone, signup_tenant


@pytest.mark.asyncio
async def test_m14_operational_reports_and_schedules(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, "مطعم التشغيل", "restaurant")
    other = await signup_tenant(client, "محل آخر", "cafe")
    headers = {**owner.auth, **CSRF}

    assert (
        await client.post("/api/v1/shifts/open", headers=headers, json={"opening_float": 5000})
    ).status_code == 201

    prod_id = (
        await client.post(
            "/api/v1/products",
            headers=headers,
            json={"name": "برجر", "price": 5000, "tax_bp": 1500, "available": True},
        )
    ).json()["id"]

    sale = await client.post(
        "/api/v1/sales",
        headers=headers,
        json={
            "idempotency_key": f"m146-sale-{owner.user_id[:6]}",
            "items": [{"product_id": prod_id, "qty_milli": 2000}],
            "payments": [{"method": "cash", "amount": 10000}],
        },
    )
    assert sale.status_code == 201, sale.text

    # 1) Staff performance + 5% (500 bp) commission
    st_res = await client.get(
        "/api/v1/reports/staff?period=today&commission_bp=500", headers=owner.auth
    )
    assert st_res.status_code == 200, st_res.text
    st = st_res.json()
    assert len(st["items"]) == 1
    assert st["items"][0]["net_sales_halalas"] == 10000
    assert st["items"][0]["estimated_commission_halalas"] == 500

    # 2) Shifts report
    sh_res = await client.get("/api/v1/reports/shifts?period=today", headers=owner.auth)
    assert sh_res.status_code == 200, sh_res.text
    assert len(sh_res.json()["items"]) == 1
    assert sh_res.json()["items"][0]["opening_float_halalas"] == 5000

    # 3) Discounts & refunds report
    dr_res = await client.get("/api/v1/reports/discounts-refunds?period=today", headers=owner.auth)
    assert dr_res.status_code == 200, dr_res.text
    assert dr_res.json()["refunds_gross_halalas"] == 0

    # 4) Report schedules CRUD + run-now + RLS
    sched = await client.post(
        "/api/v1/reports/schedules",
        headers=headers,
        json={
            "dataset": "sales",
            "format": "pdf",
            "cadence": "daily",
            "recipient_email": "owner@riwaq.local",
        },
    )
    assert sched.status_code == 201, sched.text
    sid = sched.json()["id"]

    # Cross-tenant isolation -> 404
    assert (
        await client.delete(f"/api/v1/reports/schedules/{sid}", headers={**other.auth, **CSRF})
    ).status_code == 404

    run_res = await client.post(f"/api/v1/reports/schedules/{sid}/run-now", headers=headers)
    assert run_res.status_code == 200, run_res.text
    assert run_res.json()["last_run_at"] is not None
    assert run_res.json()["bytes"] > 500

    # Cashier 403
    c_phone = new_phone()
    assert (
        await client.post(
            "/api/v1/staff",
            headers=headers,
            json={"display_name": "كاشير", "phone": c_phone, "role_key": "cashier"},
        )
    ).status_code == 201
    c_sess = await login_with_otp(client, sms, c_phone)
    for url in (
        "/api/v1/reports/staff",
        "/api/v1/reports/shifts",
        "/api/v1/reports/discounts-refunds",
        "/api/v1/reports/schedules",
    ):
        r = await client.get(url, headers=c_sess.auth)
        assert r.status_code == 403
        assert r.json()["message"] == "ليس لديك صلاحية لهذا الإجراء."
