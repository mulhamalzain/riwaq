"""Append-only activity log (PRD 8.5). Writes go through the tenant-bound session."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7

Source = Literal["user", "ai", "template", "system"]


async def record(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    actor: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: uuid.UUID | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    source: Source = "user",
) -> None:
    await db.execute(
        text(
            """
            insert into audit_log (id, tenant_id, actor_user_id, source, action, entity,
                                   entity_id, before, after)
            values (:id, :t, :actor, :source, :action, :entity, :eid,
                    cast(:before as jsonb), cast(:after as jsonb))
            """
        ),
        {
            "id": uuid7(),
            "t": tenant_id,
            "actor": actor,
            "source": source,
            "action": action,
            "entity": entity,
            "eid": entity_id,
            "before": json.dumps(before, ensure_ascii=False, default=str) if before else None,
            "after": json.dumps(after, ensure_ascii=False, default=str) if after else None,
        },
    )
