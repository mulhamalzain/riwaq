"""Config engine API (PRD 9.4): published config, draft with optimistic locking, publish,
version history, restore, reset to template; and CRUD for fully custom records."""

from __future__ import annotations

import base64
import copy
import json
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.board import (
    apply_payment_fields,
    payment_state,
    tell_customer_if_ready,
)
from app.config_engine.diff import describe_changes
from app.config_engine.models import Entity, TenantConfig
from app.config_engine.records_validate import validate_record
from app.config_engine.schedule import free_slot, hold_slot
from app.config_engine.templates import business_types, needs_config, template_config
from app.config_engine.validate import ConfigInvalidError, check_change, live, validate_config
from app.core import audit
from app.core.deps import TenantContext, member, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import VALIDATION_MESSAGES

router = APIRouter(prefix="/api/v1", tags=["config"])

Member = Annotated[TenantContext, Depends(member())]
Editor = Annotated[TenantContext, Depends(require("builder.edit"))]
Publisher = Annotated[TenantContext, Depends(require("builder.publish"))]
RecordsView = Annotated[TenantContext, Depends(require("records.view"))]
RecordsEdit = Annotated[TenantContext, Depends(require("records.edit"))]


class DraftIn(BaseModel):
    config: dict[str, Any]
    draft_version: int = Field(ge=1)


class PublishIn(BaseModel):
    draft_version: int = Field(ge=1)


class RecordIn(BaseModel):
    data: dict[str, Any] = Field(max_length=200)


# ------------------------------------------------------------------------- service


BIN_DAYS = 30


def purge_recycle_bin(raw: dict[str, Any]) -> dict[str, Any]:
    """Drop fields/views soft-deleted more than 30 days ago (PRD 9.4 recycle bin). Record
    data in those fields stays in the database; only the definitions leave the config."""
    from datetime import UTC, datetime, timedelta

    cutoff = datetime.now(UTC) - timedelta(days=BIN_DAYS)

    def expired(item: dict[str, Any]) -> bool:
        stamp = item.get("deleted_at")
        if not stamp:
            return False
        try:
            return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")) < cutoff
        except ValueError:
            return False

    out = dict(raw)
    out["entities"] = [
        {**e, "fields": [f for f in e.get("fields", []) if not expired(f)]}
        for e in raw.get("entities", [])
        if not expired(e)
    ]
    out["views"] = [v for v in raw.get("views", []) if not expired(v)]
    return out


async def initialize_config(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    business_type: str,
    actor: uuid.UUID,
    needs: list[str] | None = None,
) -> None:
    """Called at signup inside the new tenant's transaction (PRD 11.1; «نشاط آخر» 11.3)."""
    raw = needs_config(needs) if needs is not None else template_config(business_type)
    config = validate_config(raw).model_dump(mode="json", exclude_none=True)
    await db.execute(
        text(
            "insert into tenant_configs (tenant_id, draft, draft_version, published_version, "
            "updated_by) values (:t, cast(:c as jsonb), 1, 1, :u)"
        ),
        {"t": tenant_id, "c": json.dumps(config, ensure_ascii=False), "u": actor},
    )
    await _insert_version(db, tenant_id, 1, config, "template", actor)


async def _insert_version(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    version: int,
    config: dict[str, Any],
    source: str,
    actor: uuid.UUID,
) -> None:
    await db.execute(
        text(
            "insert into config_versions (id, tenant_id, version, config, source, created_by) "
            "values (:id, :t, :v, cast(:c as jsonb), :s, :u)"
        ),
        {
            "id": uuid7(),
            "t": tenant_id,
            "v": version,
            "c": json.dumps(config, ensure_ascii=False),
            "s": source,
            "u": actor,
        },
    )


async def _state(db: AsyncSession, lock: bool = False) -> Any:
    row = (
        await db.execute(
            text(
                "select tc.draft, tc.draft_version, tc.published_version, cv.config as published "
                "from tenant_configs tc join config_versions cv "
                "on cv.tenant_id = tc.tenant_id and cv.version = tc.published_version"
                + (" for update of tc" if lock else "")
            )
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def published_config(db: AsyncSession) -> TenantConfig:
    return TenantConfig.model_validate((await _state(db)).published)


async def _has_data_map(db: AsyncSession) -> dict[str, set[str]]:
    """Which record fields currently hold values, per entity (for safe type changes),
    including custom fields of products and customers (attrs)."""
    rows = await db.execute(
        text(
            "select entity, jsonb_object_keys(data) as field from records "
            "where deleted_at is null group by entity, field "
            "union select 'product', k from products, jsonb_object_keys(attrs) k "
            "where deleted_at is null "
            "union select 'customer', k from customers, jsonb_object_keys(attrs) k "
            "where deleted_at is null"
        )
    )
    out: dict[str, set[str]] = {}
    for r in rows:
        out.setdefault(r.entity, set()).add(r.field)
    return out


def _invalid(exc: ConfigInvalidError) -> AppError:
    return AppError(
        "CONFIG_INVALID",
        status_code=422,
        extra={
            "problems": [
                {"code": p.code, "message": p.message, "path": p.path} for p in exc.problems
            ]
        },
    )


async def _checked(db: AsyncSession, raw: dict[str, Any], published: TenantConfig) -> TenantConfig:
    data = await _has_data_map(db)
    try:
        candidate = validate_config(raw)
        check_change(published, candidate, has_data=lambda e, f: f in data.get(e, set()))
    except ConfigInvalidError as exc:
        raise _invalid(exc) from exc
    return candidate


async def _publish(
    ctx: TenantContext, config: dict[str, Any], source: str, *, reset_draft: bool
) -> int:
    state = await _state(ctx.db, lock=True)
    version = int(state.published_version) + 1
    await _insert_version(
        ctx.db, ctx.principal.tenant_id, version, config, source, ctx.principal.user_id
    )
    await ctx.db.execute(
        text("update tenant_configs set published_version=:v, updated_at=now(), updated_by=:u"),
        {"v": version, "u": ctx.principal.user_id},
    )
    if reset_draft:  # restore/reset also replace the draft so editing continues from it
        await ctx.db.execute(
            text(
                "update tenant_configs set draft=cast(:c as jsonb), draft_version=draft_version+1"
            ),
            {"c": json.dumps(config, ensure_ascii=False)},
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="config.published",
        entity="config",
        after={"version": version, "source": source},
    )
    return version


# --------------------------------------------------------------------------- config


@router.get("/config")
async def get_config(ctx: Member) -> dict[str, Any]:
    state = await _state(ctx.db)
    return {"version": state.published_version, "config": state.published}


@router.get("/config/draft")
async def get_draft(ctx: Editor) -> dict[str, Any]:
    state = await _state(ctx.db)
    return {
        "draft_version": state.draft_version,
        "published_version": state.published_version,
        "config": state.draft,
    }


@router.put("/config/draft")
async def save_draft(body: DraftIn, ctx: Editor) -> dict[str, Any]:
    state = await _state(ctx.db, lock=True)
    if state.draft_version != body.draft_version:
        raise AppError("DRAFT_CONFLICT", status_code=409)
    published = TenantConfig.model_validate(state.published)
    candidate = await _checked(ctx.db, purge_recycle_bin(body.config), published)
    clean = candidate.model_dump(mode="json", exclude_none=True)
    await ctx.db.execute(
        text(
            "update tenant_configs set draft=cast(:c as jsonb), draft_version=draft_version+1, "
            "updated_at=now(), updated_by=:u"
        ),
        {"c": json.dumps(clean, ensure_ascii=False), "u": ctx.principal.user_id},
    )
    return {
        "draft_version": body.draft_version + 1,
        "changes": describe_changes(published, candidate),
    }


@router.get("/config/diff")
async def draft_diff(ctx: Editor) -> dict[str, Any]:
    state = await _state(ctx.db)
    return {
        "changes": describe_changes(
            TenantConfig.model_validate(state.published), TenantConfig.model_validate(state.draft)
        )
    }


@router.post("/config/publish")
async def publish(body: PublishIn, ctx: Publisher) -> dict[str, Any]:
    state = await _state(ctx.db, lock=True)
    if state.draft_version != body.draft_version:
        raise AppError("DRAFT_CONFLICT", status_code=409)
    candidate = await _checked(ctx.db, state.draft, TenantConfig.model_validate(state.published))
    version = await _publish(
        ctx, candidate.model_dump(mode="json", exclude_none=True), "user", reset_draft=False
    )
    return {"version": version}


@router.get("/config/versions")
async def list_versions(ctx: Editor) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select cv.version, cv.source, cv.created_at, u.display_name from config_versions cv "
            "left join users u on u.id = cv.created_by order by cv.version"
        )
    )
    return {
        "items": [
            {
                "version": r.version,
                "source": r.source,
                "created_at": r.created_at.isoformat(),
                "by": r.display_name or "",
            }
            for r in rows
        ]
    }


@router.post("/config/versions/{version}/restore")
async def restore_version(version: int, ctx: Publisher) -> dict[str, Any]:
    row = (
        await ctx.db.execute(
            text("select config from config_versions where version=:v"), {"v": version}
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    candidate = await _checked(ctx.db, row.config, await published_config(ctx.db))
    new_version = await _publish(
        ctx, candidate.model_dump(mode="json", exclude_none=True), "restore", reset_draft=True
    )
    return {"version": new_version}


@router.post("/config/reset-template")
async def reset_template(ctx: Publisher) -> dict[str, Any]:
    current = await published_config(ctx.db)
    candidate = await _checked(ctx.db, template_config(current.business_type), current)
    new_version = await _publish(
        ctx, candidate.model_dump(mode="json", exclude_none=True), "template", reset_draft=True
    )
    return {"version": new_version}


# ---------------------------------------------------------------- business type


class BusinessTypeIn(BaseModel):
    business_type: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    mode: Literal["merge", "replace"]


_STRUCTURE = ("entities", "views", "navigation", "modules")


def _merged(current: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """«دمج»: the new type's parts are added; nothing the shop has is removed or changed."""
    out = copy.deepcopy(current)
    for part, key in (("entities", "key"), ("views", "key"), ("navigation", "view")):
        have = {item[key] for item in out.get(part, [])}
        out[part] = out.get(part, []) + [i for i in target.get(part, []) if i[key] not in have]
    out["modules"] = out.get("modules", []) + [
        m for m in target.get("modules", []) if m not in out.get("modules", [])
    ]
    out["business_type"] = target["business_type"]
    return out


def _replaced(current: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """«استبدال»: the screens become the new type's; the look and cashier settings stay."""
    out = {k: v for k, v in copy.deepcopy(current).items() if k not in _STRUCTURE}
    out.update({k: copy.deepcopy(target[k]) for k in _STRUCTURE if k in target})
    out["business_type"] = target["business_type"]
    return out


async def _type_change(
    ctx: TenantContext, body: BusinessTypeIn
) -> tuple[TenantConfig, TenantConfig]:
    current = await published_config(ctx.db)
    if body.business_type not in business_types() or body.business_type == current.business_type:
        raise AppError(
            "VALIDATION_ERROR",
            status_code=422,
            extra={"fields": {"business_type": VALIDATION_MESSAGES["invalid"]}},
        )
    now = current.model_dump(mode="json", exclude_none=True)
    target = template_config(body.business_type)
    raw = _merged(now, target) if body.mode == "merge" else _replaced(now, target)
    return current, await _checked(ctx.db, raw, current)


@router.post("/config/business-type/preview")
async def preview_business_type(body: BusinessTypeIn, ctx: Publisher) -> dict[str, Any]:
    """M9.7 (PRD 11.4): the difference before anything changes (nothing is saved)."""
    current, candidate = await _type_change(ctx, body)
    return {"changes": describe_changes(current, candidate)}


@router.post("/config/business-type")
async def change_business_type(body: BusinessTypeIn, ctx: Publisher) -> dict[str, Any]:
    """M9.7: publish the merged or replaced setup. The previous version stays in the history
    (restorable) and no data is deleted: records of screens no longer shown are kept."""
    current, candidate = await _type_change(ctx, body)
    version = await _publish(
        ctx, candidate.model_dump(mode="json", exclude_none=True), "template", reset_draft=True
    )
    await ctx.db.execute(
        text("update tenants set business_type=:b where id=:t"),
        {"b": body.business_type, "t": ctx.principal.tenant_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="tenant.business_type_changed",
        entity="tenant",
        entity_id=ctx.principal.tenant_id,
        before={"business_type": current.business_type},
        after={"business_type": body.business_type, "mode": body.mode},
    )
    return {"version": version}


# -------------------------------------------------------------------------- records


async def _records_entity(db: AsyncSession, key: str) -> Entity:
    config = await published_config(db)
    entity: Entity | None = next((e for e in live(config.entities) if e.key == key), None)
    if entity is None or entity.storage != "records":
        raise AppError("NOT_FOUND", status_code=404)
    return entity


async def _check_relations(db: AsyncSession, entity: Entity, data: dict[str, Any]) -> None:
    errors: dict[str, str] = {}
    for f in live(entity.fields):
        value = data.get(f.key)
        if f.type == "relation" and value:
            found = (
                await db.execute(
                    text(
                        "select 1 from records where id=cast(:id as uuid) and entity=:e "
                        "and deleted_at is null"
                    ),
                    {"id": value, "e": f.relation_entity},
                )
            ).first()
            if not found:
                from app.core.messages import VALIDATION_MESSAGES

                errors[f.key] = VALIDATION_MESSAGES["relation"]
    if errors:
        raise AppError("VALIDATION_ERROR", status_code=422, extra={"fields": errors})


def _record(row: Any, entity: Entity) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "data": row.data,
        # M9.2/M9.3: collected at the cashier (and the balance for items with a deposit).
        **payment_state(entity, row.data, int(row.paid_amount)),
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


async def _get_record(db: AsyncSession, entity: str, record_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text(
                "select id, data, created_at, updated_at, "
                # M9.2/M9.3: collected at the cashier, not counting fully refunded sales.
                "coalesce((select sum(o.gross) from orders o where o.record_id=records.id "
                "and o.status <> 'refunded'), 0) as paid_amount from records "
                ""
                "where id=:id and entity=:e and deleted_at is null"
            ),
            {"id": record_id, "e": entity},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


def _cursor(record_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(record_id.bytes).decode().rstrip("=")


def _uncursor(cursor: str) -> uuid.UUID:
    try:
        return uuid.UUID(bytes=base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", status_code=422) from exc


@router.get("/records/{entity}")
async def list_records(
    entity: str,
    ctx: RecordsView,
    cursor: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    definition = await _records_entity(ctx.db, entity)
    after = _uncursor(cursor) if cursor else None
    rows = (
        await ctx.db.execute(
            text(
                "select id, data, created_at, updated_at, "
                # M9.2/M9.3: collected at the cashier, not counting fully refunded sales.
                "coalesce((select sum(o.gross) from orders o where o.record_id=records.id "
                "and o.status <> 'refunded'), 0) as paid_amount from records "
                "where entity=:e "
                "and deleted_at is null and (cast(:after as uuid) is null or id < :after) "
                "order by id desc limit :n"
            ),
            {"e": entity, "after": after, "n": limit + 1},
        )
    ).all()
    items = [_record(r, definition) for r in rows[:limit]]
    next_cursor = _cursor(rows[limit - 1].id) if len(rows) > limit else None
    return {"items": items, "next_cursor": next_cursor}


@router.post("/records/{entity}", status_code=201)
async def create_record(entity: str, body: RecordIn, ctx: RecordsEdit) -> dict[str, Any]:
    definition = await _records_entity(ctx.db, entity)
    data = apply_payment_fields(definition, validate_record(definition, body.data, partial=False))
    await _check_relations(ctx.db, definition, data)
    record_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into records (id, tenant_id, entity, data, created_by) "
            "values (:id, :t, :e, cast(:d as jsonb), :u)"
        ),
        {
            "id": record_id,
            "t": ctx.principal.tenant_id,
            "e": entity,
            "d": json.dumps(data, ensure_ascii=False),
            "u": ctx.principal.user_id,
        },
    )
    await hold_slot(ctx.db, ctx.principal.tenant_id, definition, record_id, data)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="record.created",
        entity=entity,
        entity_id=record_id,
        after=data,
    )
    return _record(await _get_record(ctx.db, entity, record_id), definition)


@router.get("/records/{entity}/{record_id}")
async def get_record(entity: str, record_id: uuid.UUID, ctx: RecordsView) -> dict[str, Any]:
    definition = await _records_entity(ctx.db, entity)
    return _record(await _get_record(ctx.db, entity, record_id), definition)


@router.patch("/records/{entity}/{record_id}")
async def update_record(
    entity: str, record_id: uuid.UUID, body: RecordIn, ctx: RecordsEdit, request: Request
) -> dict[str, Any]:
    definition = await _records_entity(ctx.db, entity)
    before = await _get_record(ctx.db, entity, record_id)
    changes = validate_record(definition, body.data, partial=True)
    merged = {**before.data, **changes}
    validate_record(definition, merged, partial=False)  # required fields must stay filled
    merged = apply_payment_fields(definition, merged)
    await _check_relations(ctx.db, definition, changes)
    await ctx.db.execute(
        text("update records set data=cast(:d as jsonb), updated_at=now() where id=:id"),
        {"d": json.dumps(merged, ensure_ascii=False), "id": record_id},
    )
    await hold_slot(ctx.db, ctx.principal.tenant_id, definition, record_id, merged)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="record.updated",
        entity=entity,
        entity_id=record_id,
        before=before.data,
        after=changes,
    )
    message = await tell_customer_if_ready(
        ctx.db,
        request.app.state.sms,
        tenant_id=ctx.principal.tenant_id,
        config=await published_config(ctx.db),
        entity=definition,
        record_id=record_id,
        before=before.data,
        after=merged,
    )
    row = await _get_record(ctx.db, entity, record_id)
    return {**_record(row, definition), "message": message}


@router.delete("/records/{entity}/{record_id}", status_code=204)
async def delete_record(entity: str, record_id: uuid.UUID, ctx: RecordsEdit) -> None:
    await _records_entity(ctx.db, entity)
    before = await _get_record(ctx.db, entity, record_id)
    await ctx.db.execute(
        text("update records set deleted_at=now() where id=:id"), {"id": record_id}
    )
    await free_slot(ctx.db, record_id)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="record.deleted",
        entity=entity,
        entity_id=record_id,
        before=before.data,
    )


@router.post("/records/{entity}/{record_id}/restore")
async def restore_record(entity: str, record_id: uuid.UUID, ctx: RecordsEdit) -> dict[str, Any]:
    """Undo a delete within 30 days."""
    definition = await _records_entity(ctx.db, entity)
    found = (
        await ctx.db.execute(
            text(
                "update records set deleted_at=null where id=:id and entity=:e "
                "and deleted_at > now() - interval '30 days' returning id"
            ),
            {"id": record_id, "e": entity},
        )
    ).first()
    if found is None:
        raise AppError("NOT_FOUND", status_code=404)
    row = await _get_record(ctx.db, entity, record_id)
    await hold_slot(ctx.db, ctx.principal.tenant_id, definition, record_id, row.data)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="record.restored",
        entity=entity,
        entity_id=record_id,
    )
    return _record(row, definition)
