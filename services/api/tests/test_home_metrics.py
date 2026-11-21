"""M7.7d (PRD 9.4): home metrics chosen and ordered in the designer; each metric is shown
only to roles allowed to see it (money needs reports.financial)."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, open_shift, product, sell


async def _set_home(client: AsyncClient, s: Any, home: dict[str, Any]) -> Any:
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    cfg["home"] = home
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    if res.status_code != 200:
        return res
    diff = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    assert "تعديل مؤشرات الرئيسية" in diff
    return await client.post(
        "/api/v1/config/publish",
        json={"draft_version": draft["draft_version"] + 1},
        headers=s.auth,
    )


async def test_home_metrics_follow_the_designer_and_permissions(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="مقهى المؤشرات", business_type="cafe")
    await open_shift(client, s)
    latte = product(await catalog(client, s), "لاتيه")
    res = await sell(
        client,
        s,
        [{"product_id": latte["id"], "qty_milli": 2000}],
        [{"method": "cash", "amount": 2 * latte["price"], "tendered": 2 * latte["price"]}],
    )
    assert res.status_code == 201, res.text

    body = (await client.get("/api/v1/reports/home", headers=s.auth)).json()
    keys = [m["key"] for m in body["metrics"]]
    assert keys == ["sales_today", "compare_yesterday", "top_products", "low_stock"]
    sales = body["metrics"][0]
    assert sales["orders_count"] == 1 and sales["net_sales"] == 2 * latte["price"]
    assert body["metrics"][2]["items"][0]["name"] == "لاتيه"

    res = await _set_home(client, s, {"metrics": ["low_stock", "sales_today"]})
    assert res.status_code == 200, res.text
    body = (await client.get("/api/v1/reports/home", headers=s.auth)).json()
    assert [m["key"] for m in body["metrics"]] == ["low_stock", "sales_today"]

    cashier = await _staff_auth(client, sms, s, "cashier")  # inventory.view only
    body = (await client.get("/api/v1/reports/home", headers=cashier)).json()
    assert [m["key"] for m in body["metrics"]] == ["low_stock"]


async def test_home_metrics_reject_unknown_or_repeated(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المؤشرات ب", business_type="cafe")
    for bad in ({"metrics": ["profit"]}, {"metrics": ["low_stock", "low_stock"]}, {"x": 1}):
        res = await _set_home(client, s, bad)
        assert res.status_code == 422, bad
