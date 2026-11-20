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

from app.ai.assistant import propose
from app.ai.ops import AssistantRefusalError, OpsInvalidError, apply_ops, parse_ops
from app.ai.store import AiStore
from app.config_engine.models import TenantConfig
from app.config_engine.router import _checked, _publish, _state
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.messages import AI_STATUS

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


@router.post("/propose")
async def propose_route(body: ProposeIn, ctx: AiUser, request: Request) -> dict[str, Any]:
    state = await _state(ctx.db)
    result = await propose(request.app.state.ai_provider, state.published, body.text)
    result.pop("invalid_outputs", None)
    if result["kind"] == "preview":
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
    token = secrets.token_urlsafe(16)
    record = {
        "version": version,
        "previous": int(state.published_version),
        "expires": time.time() + UNDO_SECONDS,
    }
    await _store(request).put(_key("u", ctx, token), json.dumps(record), UNDO_SECONDS + 60)
    return {
        "message": AI_STATUS["applied"],
        "version": version,
        "undo_token": token,
        "undo_seconds": UNDO_SECONDS,
    }


@router.post("/undo")
async def undo_route(body: UndoIn, ctx: AiUser, request: Request) -> dict[str, Any]:
    raw = await _store(request).pop(_key("u", ctx, body.token))
    if raw is None:
        raise AppError("NOT_FOUND", status_code=404)
    record = json.loads(raw)
    if time.time() > float(record["expires"]):
        raise AppError("UNDO_EXPIRED", status_code=410)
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
