"""Assistant API (PRD 10.2 steps 4-6). Nothing is applied by /propose; /apply takes a stored
proposal (once), publishes a snapshot with source «ai» and returns an undo token valid for
UNDO_SECONDS; /undo restores the previous version. Proposals and tokens are per tenant."""

from __future__ import annotations

import json
import secrets
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.ai import quota
from app.ai.assistant import forbidden_phrase, propose, starts_with_edit_verb
from app.ai.catalog import SETTINGS_STEPS, CatalogRefusalError, apply_plan, resolve, undo_plan
from app.ai.ops import AssistantRefusalError, OpsInvalidError, apply_ops, parse_ops
from app.ai.store import AiStore
from app.config_engine.models import TenantConfig
from app.config_engine.router import _checked, _publish, _state
from app.core.deps import TenantContext, can, require
from app.core.errors import AppError
from app.core.messages import AI_PREVIEW, AI_REFUSALS, AI_STATUS, MODULE_LABELS
from app.reports.answers import answer

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])
AiUser = Annotated[TenantContext, Depends(require("ai.use"))]

UNDO_SECONDS = 15
PROPOSAL_SECONDS = 600


class ProposeIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class ApplyIn(BaseModel):
    proposal_id: str = Field(min_length=8, max_length=64)


class UndoIn(BaseModel):
    token: str = Field(min_length=8, max_length=64)


def _store(request: Request) -> AiStore:
    store: AiStore = request.app.state.ai_store
    return store


def _key(kind: str, ctx: TenantContext, ident: str) -> str:
    return f"ai:{kind}:{ctx.principal.tenant_id}:{ident}"


def _visible_fields(cfg: dict[str, Any], key: str) -> list[str]:
    for e in cfg["entities"]:
        if e["key"] == key and not e.get("deleted_at"):
            return [
                f["label"] for f in e["fields"] if not f.get("deleted_at") and not f.get("hidden")
            ]
    return []


def _menu(cfg: dict[str, Any]) -> list[str]:
    views = {v["key"]: v["label"] for v in cfg["views"] if not v.get("deleted_at")}
    return [
        views[n["view"]] for n in cfg["navigation"] if not n.get("hidden") and n["view"] in views
    ]


def compare(before: dict[str, Any], raw_ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """«قبل/بعد» for the preview card: visible fields of each touched entity, the menu, and
    the enabled modules — computed by the server from the same operations."""
    after = apply_ops(before, parse_ops(raw_ops))
    out: list[dict[str, Any]] = []
    entities = [op["entity"] for op in raw_ops if "entity" in op and op["op"] != "add_view"]
    for key in dict.fromkeys(entities):
        label = next((e["label"] for e in before["entities"] if e["key"] == key), key)
        out.append({"title": label, "before": _visible_fields(before, key),
                    "after": _visible_fields(after, key)})  # fmt: skip
    if any(op["op"] in ("reorder", "remove_view", "add_view", "update_view", "update_nav",
                        "add_entity") for op in raw_ops):  # fmt: skip
        out.append({"title": AI_STATUS["menu_title"], "before": _menu(before),
                    "after": _menu(after)})  # fmt: skip
    if any(op["op"] == "toggle_module" for op in raw_ops):
        out.append({"title": AI_STATUS["modules_title"],
                    "before": [MODULE_LABELS[m] for m in before["modules"]],
                    "after": [MODULE_LABELS[m] for m in after["modules"]]})  # fmt: skip
    return out


EDIT_KINDS = {"preview", "catalog", "unavailable"}
NO_MODEL_KINDS = {"busy", "disabled"}  # the model did not answer: nothing is counted


@router.get("/quota")
async def quota_route(ctx: AiUser) -> dict[str, Any]:
    limit = await quota.limits(ctx.db, ctx.principal.tenant_id)
    used = await quota.used(ctx.db)
    names: dict[str, quota.Bucket] = {"edits": "edit", "questions": "question"}
    out: dict[str, Any] = {
        name: {"used": used[b], "limit": limit[b], "remaining": max(limit[b] - used[b], 0)}
        for name, b in names.items()
    }
    edits = out["edits"]
    out["text"] = AI_STATUS["remaining"].format(n=edits["remaining"], limit=edits["limit"])
    return out


@router.post("/propose")
async def propose_route(body: ProposeIn, ctx: AiUser, request: Request) -> dict[str, Any]:
    retry = await quota.rate_retry_after(request.app.state.limiter, ctx.principal.user_id)
    if retry is not None:
        raise AppError("AI_RATE", status_code=429, seconds=retry)
    if forbidden_phrase(body.text):  # deterministic refusal: no model call, not counted
        return {"kind": "refusal", "message": AI_REFUSALS["roles"]}
    tenant = ctx.principal.tenant_id
    limit = await quota.limits(ctx.db, tenant)
    used = await quota.used(ctx.db)
    edits_done = used["edit"] >= limit["edit"]
    if edits_done and (used["question"] >= limit["question"] or starts_with_edit_verb(body.text)):
        return {"kind": "quota", "message": AI_STATUS["quota"]}  # no model call
    state = await _state(ctx.db)
    provider = request.app.state.ai_provider
    started = time.monotonic()
    result = await propose(provider, state.published, body.text)
    duration_ms = int((time.monotonic() - started) * 1000)
    result.pop("invalid_outputs", None)
    if result["kind"] not in NO_MODEL_KINDS:
        bucket: quota.Bucket = "edit" if result["kind"] in EDIT_KINDS else "question"
        allowed = await quota.consume(ctx.db, tenant, bucket, limit[bucket])
        await quota.log_call(
            ctx.db, tenant_id=tenant, user_id=ctx.principal.user_id, kind=bucket,
            provider=provider.name, model=provider.model_for("ops"),
            duration_ms=duration_ms, ok=result["kind"] != "unclear",
        )  # fmt: skip
        if not allowed:
            return {"kind": "quota", "message": AI_STATUS["quota"]}
    elif provider is not None:
        await quota.log_call(
            ctx.db, tenant_id=tenant, user_id=ctx.principal.user_id, kind="error",
            provider=provider.name, model=provider.model_for("ops"),
            duration_ms=duration_ms, ok=False,
        )  # fmt: skip
    if result["kind"] == "reports":
        request_ = result["report"]
        money_tool = request_["tool"] != "low_stock"
        if money_tool and not can(ctx.principal, "reports.financial"):
            return {"kind": "refusal", "message": AI_REFUSALS["no_financial"]}
        if not money_tool and not (
            can(ctx.principal, "reports.view") or can(ctx.principal, "inventory.view")
        ):
            return {"kind": "refusal", "message": AI_REFUSALS["no_reports"]}
        lines = await answer(ctx.db, request_, list(ctx.principal.branch_ids))
        return {"kind": "report", "lines": lines}
    if result["kind"] == "unavailable":
        result.pop("ops", None)  # recognised only; nothing to apply (M12)
    if result["kind"] == "catalog":
        try:
            plan, lines = await resolve(ctx.db, result["ops"])
        except CatalogRefusalError as exc:
            return {"kind": "refusal", "message": exc.message}
        proposal_id = secrets.token_urlsafe(16)
        saved = json.dumps({"kind": "catalog", "plan": plan})
        await _store(request).put(_key("p", ctx, proposal_id), saved, PROPOSAL_SECONDS)
        return {
            "kind": "catalog",
            "title": AI_PREVIEW["title"],
            "lines": lines,
            "ops": result["ops"],
            "proposal_id": proposal_id,
        }
    if result["kind"] == "preview":
        result["compare"] = compare(state.published, result["ops"])
        proposal_id = secrets.token_urlsafe(16)
        saved = json.dumps({"ops": result["ops"], "version": state.published_version})
        await _store(request).put(_key("p", ctx, proposal_id), saved, PROPOSAL_SECONDS)
        result["proposal_id"] = proposal_id
    return result


@router.post("/apply")
async def apply_route(body: ApplyIn, ctx: AiUser, request: Request) -> dict[str, Any]:
    raw = await _store(request).pop(_key("p", ctx, body.proposal_id))
    if raw is None:
        raise AppError("NOT_FOUND", status_code=404)
    saved = json.loads(raw)
    # M8.12: the assistant never grants more than the role has. Applying needs the same
    # permission as doing the change by hand (prices: catalog.edit; screens: builder.publish).
    needed = {"catalog.edit"} if saved.get("kind") == "catalog" else {"builder.publish"}
    if saved.get("kind") == "catalog":
        steps = {step["op"] for step in saved["plan"]}
        # M12.b: loyalty rules are settings (settings.edit by hand); products need catalog.edit.
        needed = ({"settings.edit"} if steps & SETTINGS_STEPS else set()) | (
            {"catalog.edit"} if steps - SETTINGS_STEPS else set()
        )
    if not all(can(ctx.principal, p) for p in needed):
        raise AppError("PERMISSION_DENIED", status_code=403)
    if saved.get("kind") == "catalog":
        try:
            undo = await apply_plan(ctx, saved["plan"])
        except CatalogRefusalError as exc:
            raise AppError("AI_STALE", status_code=409) from exc
        return await _undo_token(request, ctx, {"kind": "catalog", "undo": undo})
    state = await _state(ctx.db, lock=True)
    if state.draft != state.published:
        raise AppError("DRAFT_PENDING", status_code=409)
    try:
        changed = apply_ops(state.published, parse_ops(saved["ops"]))
    except (OpsInvalidError, AssistantRefusalError) as exc:
        raise AppError("AI_STALE", status_code=409) from exc
    published = TenantConfig.model_validate(state.published)
    candidate = await _checked(ctx.db, changed, published)
    version = await _publish(
        ctx, candidate.model_dump(mode="json", exclude_none=True), "ai", reset_draft=True
    )
    record = {"kind": "config", "version": version, "previous": int(state.published_version)}
    return await _undo_token(request, ctx, record)


async def _undo_token(
    request: Request, ctx: TenantContext, record: dict[str, Any]
) -> dict[str, Any]:
    token = secrets.token_urlsafe(16)
    record = {**record, "expires": time.time() + UNDO_SECONDS}
    await _store(request).put(_key("u", ctx, token), json.dumps(record), UNDO_SECONDS + 60)
    out: dict[str, Any] = {
        "message": AI_STATUS["applied"],
        "undo_token": token,
        "undo_seconds": UNDO_SECONDS,
    }
    if "version" in record:
        out["version"] = record["version"]
    return out


@router.post("/undo")
async def undo_route(body: UndoIn, ctx: AiUser, request: Request) -> dict[str, Any]:
    raw = await _store(request).pop(_key("u", ctx, body.token))
    if raw is None:
        raise AppError("NOT_FOUND", status_code=404)
    record = json.loads(raw)
    if time.time() > float(record["expires"]):
        raise AppError("UNDO_EXPIRED", status_code=410)
    if record.get("kind") == "catalog":
        try:
            await undo_plan(ctx, record["undo"])
        except CatalogRefusalError as exc:
            if exc.message == "sold":
                raise AppError("AI_PRODUCT_SOLD", status_code=409) from exc
            if exc.message == "promo_used":
                raise AppError("AI_PROMO_USED", status_code=409) from exc
            raise AppError("AI_STALE", status_code=409) from exc
        return {"undone": True}
    state = await _state(ctx.db, lock=True)
    if int(state.published_version) != int(record["version"]):
        raise AppError("AI_STALE", status_code=409)
    row = (
        await ctx.db.execute(
            text("select config from config_versions where version=:v"), {"v": record["previous"]}
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    version = await _publish(ctx, row.config, "restore", reset_draft=True)
    return {"version": version}
