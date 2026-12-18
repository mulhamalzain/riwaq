"""Images of items (products, records): uploaded, re-encoded like the logo, stored per shop under
t/{tenant_id}/media/. A field stores the returned id, never a link (UX-1.8, PRD 14)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, UploadFile

from app.branding.router import MAX_BYTES, reencode
from app.core.deps import TenantContext, can, member
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.storage import Storage, tenant_key

router = APIRouter(prefix="/api/v1/media", tags=["media"])
Member = Annotated[TenantContext, Depends(member())]
EDIT = ("catalog.edit", "customers.edit", "records.edit", "expenses.manage")


def _storage(request: Request) -> Storage:
    return request.app.state.storage  # type: ignore[no-any-return]


def _key(ctx: TenantContext, media_id: uuid.UUID) -> str:
    return tenant_key(ctx.principal.tenant_id, f"media/{media_id}.png")


@router.post("", status_code=201)
async def upload(file: UploadFile, ctx: Member, request: Request) -> dict[str, str]:
    if not any(can(ctx.principal, p) for p in EDIT):
        raise AppError("PERMISSION_DENIED", status_code=403)
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError("IMAGE_TOO_BIG", status_code=413)
    try:
        png = reencode(data, max_side=1024)
    except AppError as exc:
        raise AppError("IMAGE_INVALID", status_code=422) from exc
    media_id = uuid7()
    await _storage(request).put(_key(ctx, media_id), png, "image/png")
    return {"id": str(media_id)}


@router.get("/{media_id}")
async def read(media_id: uuid.UUID, ctx: Member, request: Request) -> Response:
    png = await _storage(request).get(_key(ctx, media_id))
    if png is None:
        raise AppError("NOT_FOUND", status_code=404)
    # An id never changes content, so the browser may keep it.
    headers = {"Cache-Control": "private, max-age=86400, immutable"}
    return Response(png, media_type="image/png", headers=headers)
