"""Bring shops created before UX-1 in line with their business type (safe to run many times).

  python -m app.tools.fit_shops            report only, changes nothing
  python -m app.tools.fit_shops --apply    publish a new version where needed

It only replaces wording that is still the old default («المنتجات» for a barber) and puts back the
system name field of the product when it was renamed. Each change is a new published version, so
the owner can restore the previous one in the designer."""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config_engine.diff import describe_changes
from app.config_engine.templates import is_service, service_words
from app.config_engine.validate import validate_config
from app.core import audit
from app.core.config import Settings
from app.core.ids import uuid7
from app.db.tenancy import bind_tenant

NAME_LABELS = {True: "اسم الخدمة", False: "اسم المنتج"}


def fitted(config: dict[str, Any], business_type: str) -> dict[str, Any]:
    out = copy.deepcopy(config)
    service = is_service(business_type)
    if service:
        service_words(out)
    for entity in out["entities"]:
        if entity["key"] == "product":
            for field in entity["fields"]:
                if field["key"] == "name":
                    field["label"] = NAME_LABELS[service]
    return out


async def fit_shop(db: AsyncSession, tenant_id: uuid.UUID, apply: bool) -> list[str]:
    """Changes needed for one shop, in Arabic; published when `apply`."""
    await bind_tenant(db, tenant_id)
    kind = (
        await db.execute(text("select business_type from tenants where id=:t"), {"t": tenant_id})
    ).scalar_one()
    row = (
        await db.execute(
            text(
                "select tc.draft, tc.published_version as v, cv.config, cv.created_by "
                "from tenant_configs tc join config_versions cv on cv.tenant_id = tc.tenant_id "
                "and cv.version = tc.published_version for update of tc"
            )
        )
    ).first()
    if row is None:
        return []
    new = fitted(row.config, kind)
    if new == row.config:
        return []
    changes = describe_changes(validate_config(row.config), validate_config(new))
    if apply:
        version = int(row.v) + 1
        body = json.dumps(new, ensure_ascii=False)
        await db.execute(
            text(
                "insert into config_versions (id, tenant_id, version, config, source, created_by) "
                "values (:id, :t, :v, cast(:c as jsonb), 'template', :u)"
            ),
            {"id": uuid7(), "t": tenant_id, "v": version, "c": body, "u": row.created_by},
        )
        # An unpublished draft is the owner's work in progress: only its wording is fitted.
        draft = json.dumps(fitted(row.draft, kind), ensure_ascii=False)
        await db.execute(
            text(
                "update tenant_configs set published_version=:v, draft=cast(:d as jsonb), "
                "draft_version=draft_version+1, updated_at=now()"
            ),
            {"v": version, "d": draft},
        )
        await audit.record(
            db,
            tenant_id=tenant_id,
            actor=row.created_by,
            action="config.fitted",
            entity="config",
            after={"version": version, "changes": changes},
        )
    return changes


async def main(apply: bool) -> None:
    conf = Settings()  # type: ignore[call-arg]  # read from env
    engine = create_async_engine(conf.database_url)
    make = async_sessionmaker(engine, expire_on_commit=False)
    async with make() as db:
        ids = (await db.execute(text("select id from tenants where deleted_at is null"))).scalars()
        shops = list(ids)
    changed = 0
    for tenant_id in shops:
        async with make() as db, db.begin():
            if await fit_shop(db, tenant_id, apply):
                changed += 1
    await engine.dispose()
    print(f"shops={len(shops)} {'changed' if apply else 'need change'}={changed}")


if __name__ == "__main__":
    asyncio.run(main("--apply" in sys.argv))
