"""M15.5: Public platform status endpoint."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_public_status_returns_real_components(client: AsyncClient) -> None:
    res = await client.get("/api/v1/public/status")
    assert res.status_code == 200
    body = res.json()
    assert body["overall"] in {"operational", "degraded"}
    assert "checked_at" in body
    keys = {c["key"] for c in body["components"]}
    assert {"api", "database", "redis", "storage"} <= keys
    for comp in body["components"]:
        assert comp["status"] in {"operational", "degraded"}
        assert comp["label"]
