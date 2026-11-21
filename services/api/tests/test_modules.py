"""M7.7e (PRD 9.4): turning a module off in the designer. Today the cashier (pos) is the
module with real screens; the server refuses new sales while it is off, but never refuses
offline sales already paid for (they carry occurred_at)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog, key, open_shift, product


async def _set_modules(client: AsyncClient, s: Any, change: Any) -> list[str]:
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    cfg["modules"] = change(cfg["modules"])
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    changes = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    res = await client.post(
        "/api/v1/config/publish",
        json={"draft_version": draft["draft_version"] + 1},
        headers=s.auth,
    )
    assert res.status_code == 200, res.text
    return changes


async def test_cashier_module_off_refuses_new_sales_but_keeps_offline_ones(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى الوحدات", business_type="cafe")
    await open_shift(client, s)
    latte = product(await catalog(client, s), "لاتيه")
    changes = await _set_modules(client, s, lambda m: [x for x in m if x != "pos"])
    assert "إيقاف وحدة «الكاشير»" in changes

    def body(**extra: Any) -> dict[str, Any]:
        return {
            "idempotency_key": key(),
            "order_type": "takeaway",
            "items": [{"product_id": latte["id"], "qty_milli": 1000}],
            "payments": [{"method": "cash", "amount": latte["price"], "tendered": latte["price"]}],
            **extra,
        }

    res = await client.post("/api/v1/sales", json=body(), headers=s.auth)
    assert res.status_code == 409
    assert res.json() == {
        "code": "MODULE_OFF",
        "message": "وحدة الكاشير متوقفة. فعّلها من المصمّم.",
    }
    offline = body(occurred_at=datetime.now(UTC).isoformat())
    assert (await client.post("/api/v1/sales", json=offline, headers=s.auth)).status_code == 201

    changes = await _set_modules(client, s, lambda m: [*m, "pos"])
    assert "تفعيل وحدة «الكاشير»" in changes
    assert (await client.post("/api/v1/sales", json=body(), headers=s.auth)).status_code == 201
