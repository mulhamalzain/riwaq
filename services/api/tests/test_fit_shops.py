"""UX-1.2 and 1.5: shops created before the change get wording that fits, as a restorable version."""

from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.tools.fit_shops import fit_shop
from tests.api_helpers import signup_tenant


async def test_old_shop_is_fitted_once_and_can_be_restored(
    client: AsyncClient, app_engine: AsyncEngine
) -> None:
    s = await signup_tenant(client, name="ملهم", business_type="tailor_men")
    draft = (await client.get("/api/v1/config/draft", headers=s.auth)).json()
    cfg, v = draft["config"], draft["draft_version"]
    product = next(e for e in cfg["entities"] if e["key"] == "product")
    # As it was: generic wording, and the name field renamed by mistake.
    product.update(label="منتج", label_plural="المنتجات")
    next(f for f in product["fields"] if f["key"] == "name")["label"] = "اسباييش لاتيه"
    next(f for f in product["fields"] if f["key"] == "sku")["label"] = "رقم الثوب"
    next(x for x in cfg["views"] if x["key"] == "products")["label"] = "المنتجات"
    await client.put(
        "/api/v1/config/draft", json={"config": cfg, "draft_version": v}, headers=s.auth
    )
    await client.post("/api/v1/config/publish", json={"draft_version": v + 1}, headers=s.auth)

    make = async_sessionmaker(app_engine, expire_on_commit=False)
    tenant = uuid.UUID(s.tenant_id)
    async with make() as db, db.begin():
        assert await fit_shop(db, tenant, apply=False)
    before = (await client.get("/api/v1/config", headers=s.auth)).json()
    assert before["version"] == 2  # report only: nothing published
    async with make() as db, db.begin():
        assert await fit_shop(db, tenant, apply=True)
    after = (await client.get("/api/v1/config", headers=s.auth)).json()
    product = next(e for e in after["config"]["entities"] if e["key"] == "product")
    labels = {f["key"]: f["label"] for f in product["fields"]}
    assert after["version"] == 3 and product["label_plural"] == "الخدمات"
    assert labels["name"] == "اسم الخدمة" and labels["sku"] == "رقم الثوب"  # owner's own word kept
    async with make() as db, db.begin():
        assert await fit_shop(db, tenant, apply=True) == []  # second run changes nothing
    res = await client.post("/api/v1/config/versions/2/restore", headers=s.auth)
    assert res.status_code == 200
