"""M7.7c (PRD 9.4): public menu colours and section order in the published config.
The public menu that uses them arrives in M13."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import signup_tenant


async def _save(client: AsyncClient, s: Any, storefront: dict[str, Any]) -> Any:
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg = draft["config"]
    cfg["storefront"] = storefront
    return await client.put(
        "/api/v1/config/draft",
        json={"config": cfg, "draft_version": draft["draft_version"]},
        headers=s.auth,
    )


async def test_storefront_colours_and_section_order(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى المنيو", business_type="cafe")
    res = await _save(client, s, {"brand_color": "#F5D90A", "section_order": ["c2", "c1"]})
    assert res.status_code == 200, res.text
    diff = (await client.get("/api/v1/config/diff", headers=s.auth)).json()["changes"]
    assert "تعديل ألوان المنيو وترتيبه" in diff

    for bad in (
        {"brand_color": "red"},
        {"brand_color": "#FFF"},
        {"brand_color": "#GG0000"},
        {"x": 1},
    ):
        res = await _save(client, s, bad)
        assert res.status_code == 422, bad
