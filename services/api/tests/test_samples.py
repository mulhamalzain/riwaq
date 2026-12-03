"""M9.8a (PRD 11.1): «حذف كل المنتجات النموذجية» in one tap, with «تراجع». Only the starter items
go; what the owner added stays. Deleted items stay 30 days in the recycle bin."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import signup_tenant
from tests.test_pos_api import catalog


async def test_delete_samples_then_undo(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الأمثلة", business_type="cafe")
    own = await client.post(
        "/api/v1/data/products",
        json={"data": {"name": "كيكة البيت", "price": 1500}},
        headers=s.auth,
    )
    assert own.status_code == 201, own.text
    samples = len((await catalog(client, s))["products"]) - 1

    res = await client.post("/api/v1/products/delete-samples", headers=s.auth)
    assert res.status_code == 200, res.text
    assert res.json()["deleted"] == samples and len(res.json()["ids"]) == samples
    assert [p["name"] for p in (await catalog(client, s))["products"]] == ["كيكة البيت"]

    for pid in res.json()["ids"]:  # «تراجع»
        back = await client.post(f"/api/v1/data/products/{pid}/restore", headers=s.auth)
        assert back.status_code == 200, back.text
    assert len((await catalog(client, s))["products"]) == samples + 1
