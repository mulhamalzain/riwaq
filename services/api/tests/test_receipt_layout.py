"""M7.7b (PRD 9.4): receipt layout in the published config; review QR on the sale payload."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog, open_shift, product, sell


async def _publish(client: AsyncClient, s: Any, receipt: dict[str, Any]) -> Any:
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    cfg["receipt"] = receipt
    res = await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )
    if res.status_code != 200:
        return res
    diff = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    assert "تعديل شكل الإيصال" in diff
    return await client.post(
        "/api/v1/config/publish",
        json={"draft_version": draft["draft_version"] + 1},
        headers=s.auth,
    )


async def _sale(client: AsyncClient, s: Any) -> dict[str, Any]:
    latte = product(await catalog(client, s), "لاتيه")
    res = await sell(
        client,
        s,
        [{"product_id": latte["id"], "qty_milli": 1000}],
        [{"method": "cash", "amount": latte["price"], "tendered": latte["price"]}],
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_receipt_layout_and_review_qr(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الإيصال", business_type="cafe")
    await open_shift(client, s)
    assert "review_qr_svg" not in await _sale(client, s)

    receipt = {
        "show_branch": False,
        "show_cr_number": False,
        "show_payments": True,
        "footer": "شكرًا لزيارتكم",
        "review_url": "https://example.com/review",
    }
    res = await _publish(client, s, receipt)
    assert res.status_code == 200, res.text
    published = (await client.get("/api/v1/config", headers=s.auth)).json()["config"]
    assert published["receipt"] == receipt
    sale = await _sale(client, s)
    assert sale["review_qr_svg"].startswith("<svg")


async def test_receipt_layout_rejects_bad_values(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الإيصال ب", business_type="cafe")
    for bad in (
        {"footer": "ا" * 121},
        {"review_url": "http://example.com"},
        {"review_url": "javascript:alert(1)"},
        {"show_vat_number": False},
    ):
        res = await _publish(client, s, bad)
        assert res.status_code == 422, bad
