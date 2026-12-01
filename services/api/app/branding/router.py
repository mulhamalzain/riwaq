"""Shop logo (M7.7g, PRD 9.4 and 14). Upload is images only, 5 MB max, and every file is decoded
and re-encoded as a fresh PNG: metadata and anything hidden in the original never reach storage.
Key: t/{tenant_id}/branding/logo.png. Anyone in the shop may read it (receipts); editing needs
settings.edit."""

from __future__ import annotations

import io
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core import audit
from app.core.deps import TenantContext, member, require
from app.core.errors import AppError
from app.core.storage import Storage, tenant_key

router = APIRouter(prefix="/api/v1/branding", tags=["branding"])
Member = Annotated[TenantContext, Depends(member())]
Editor = Annotated[TenantContext, Depends(require("settings.edit"))]

MAX_BYTES = 5 * 1024 * 1024
MAX_SIDE = 512
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}  # never SVG: it can carry scripts
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


def _storage(request: Request) -> Storage:
    return request.app.state.storage  # type: ignore[no-any-return]


def _key(ctx: TenantContext) -> str:
    return tenant_key(ctx.principal.tenant_id, "branding/logo.png")


def reencode(data: bytes, max_side: int = MAX_SIDE) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise AppError("LOGO_INVALID", status_code=422)
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            # Phone photos are stored rotated with a note in EXIF; apply it before EXIF is dropped.
            clean = ImageOps.exif_transpose(img).convert("RGBA")
    # Pillow raises SyntaxError for corrupt PNG chunks (e.g. a wrong checksum).
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ) as exc:
        raise AppError("LOGO_INVALID", status_code=422) from exc
    clean.thumbnail((max_side, max_side))
    out = io.BytesIO()
    clean.save(out, format="PNG", optimize=True)  # fresh file: no EXIF, no text chunks
    return out.getvalue()


@router.post("/logo")
async def upload_logo(file: UploadFile, ctx: Editor, request: Request) -> dict[str, Any]:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError("LOGO_TOO_BIG", status_code=413)
    png = reencode(data)
    await _storage(request).put(_key(ctx), png, "image/png")
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="branding.logo_set",
        entity="branding",
        after={"bytes": len(png)},
    )
    return {"ok": True}


@router.get("/logo")
async def get_logo(ctx: Member, request: Request) -> Response:
    png = await _storage(request).get(_key(ctx))
    if png is None:
        # Most shops have no logo: an empty answer, not an error in the browser console.
        return Response(status_code=204)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@router.delete("/logo", status_code=204)
async def delete_logo(ctx: Editor, request: Request) -> Response:
    await _storage(request).delete(_key(ctx))
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="branding.logo_removed",
        entity="branding",
    )
    return Response(status_code=204)
