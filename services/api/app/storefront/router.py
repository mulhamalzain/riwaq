"""M13.1 «المنيو العام» (PRD 13.7, 13.18): merchant storefront settings, table QR codes, and the
public menu read endpoints (catalog, branding, table binding, logo, and product images).

Security invariants:
- Every route explicitly declares its access marker (`member()`, `require("settings.edit")`, or
  `public()`).
- Public routes resolve `tenants` by `slug` (`status='active'`, `deleted_at is null`), immediately
  bind the transaction to `tenant_id` (`SET LOCAL app.tenant_id`), and check `enabled = true`
  before touching any RLS-protected table. Disabled or unknown shops return 404 «غير موجود.».
- All user-authored strings returned to the public menu pass `clean_text()` (strips HTML tags,
  angle brackets, and control characters).
- Internal product fields (`cost`, `low_stock_milli`, `made_in_batches`, `track_stock`) are never
  exposed; only `available = true` products and custom fields with `"storefront"` in `show_in`
  are returned.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.router import published_config
from app.config_engine.templates import business_types, profile
from app.config_engine.validate import live
from app.core import audit
from app.core.deps import TenantContext, UserDb, limiter_of, member, public, require
from app.core.errors import AppError
from app.core.ratelimit import enforce
from app.core.storage import Storage, tenant_key
from app.db.tenancy import bind_tenant
from app.pos.promotions import terms as promotion_terms
from app.zatca.service import qr_svg

router = APIRouter(prefix="/api/v1/storefront", tags=["storefront"])

Member = Annotated[TenantContext, Depends(member())]
Editor = Annotated[TenantContext, Depends(require("settings.edit"))]

RIYADH = ZoneInfo("Asia/Riyadh")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$")
HHMM_RE = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
TAG_RE = re.compile(r"<[^>]*>")
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
DEFAULT_BRAND_COLOR = "#0F5A50"


def clean_text(raw: str | None) -> str:
    """Strip HTML tags, stray angle brackets, and control characters from user-authored text."""
    if not raw:
        return ""
    stripped = TAG_RE.sub("", raw).replace("<", "").replace(">", "")
    stripped = CTRL_RE.sub("", stripped)
    return re.sub(r"[ \t]{2,}", " ", stripped).strip()


def _storage(request: Request) -> Storage:
    return request.app.state.storage  # type: ignore[no-any-return]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _public_origin(request: Request) -> str:
    origin = request.headers.get("origin")
    if origin and origin.startswith(("http://", "https://")):
        return origin.rstrip("/")
    scheme = request.headers.get("x-forwarded-proto") or request.url.scheme or "http"
    host = request.headers.get("host") or request.url.netloc or "localhost:8080"
    return f"{scheme}://{host}"


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def operating_status(
    opens: str | None,
    closes: str | None,
    cutoff_minutes: int,
    now_utc: datetime | None = None,
) -> tuple[bool, bool]:
    """Return `(open_now, accepting_orders)` in Asia/Riyadh time."""
    if not opens or not closes:
        return True, True
    now = (now_utc or datetime.now(UTC)).astimezone(RIYADH)
    cur = now.hour * 60 + now.minute
    start = _minutes(opens)
    end = _minutes(closes)
    if start < end:
        is_open = start <= cur < end
        mins_left = (end - cur) if is_open else 0
    else:
        # Crosses midnight, e.g. 16:00 -> 02:00
        is_open = cur >= start or cur < end
        mins_left = ((end - cur) % 1440) if is_open else 0
    if not is_open:
        return False, False
    accepting = mins_left > cutoff_minutes if cutoff_minutes > 0 else True
    return True, accepting


class StorefrontSettingsIn(BaseModel):
    slug: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    opens: str | None = None
    closes: str | None = None
    cutoff_minutes: int = Field(default=0, ge=0, le=180)
    eastern_digits: bool = False
    welcome_note: str = Field(default="", max_length=240)
    bookings_enabled: bool = False
    booking_slot_minutes: int = Field(default=60, ge=15, le=240)
    booking_advance_days: int = Field(default=14, ge=1, le=90)


async def _ensure_slug(db: AsyncSession, tenant_id: uuid.UUID) -> str:
    slug = (
        await db.execute(text("select slug from tenants where id=:id"), {"id": tenant_id})
    ).scalar()
    if slug:
        return str(slug)
    generated = f"s-{tenant_id.hex[-12:]}"
    await db.execute(
        text("update tenants set slug=:s where id=:id and slug is null"),
        {"s": generated, "id": tenant_id},
    )
    return generated


async def _read_settings_row(db: AsyncSession) -> dict[str, Any]:
    row = (await db.execute(text("select * from storefront_settings limit 1"))).first()
    if row is None:
        return {
            "enabled": True,
            "opens": None,
            "closes": None,
            "cutoff_minutes": 0,
            "eastern_digits": False,
            "welcome_note": "",
            "bookings_enabled": False,
            "booking_slot_minutes": 60,
            "booking_advance_days": 14,
        }
    return {
        "enabled": bool(row.enabled),
        "opens": row.opens,
        "closes": row.closes,
        "cutoff_minutes": int(row.cutoff_minutes),
        "eastern_digits": bool(row.eastern_digits),
        "welcome_note": clean_text(row.welcome_note),
        "bookings_enabled": bool(getattr(row, "bookings_enabled", False)),
        "booking_slot_minutes": int(getattr(row, "booking_slot_minutes", 60)),
        "booking_advance_days": int(getattr(row, "booking_advance_days", 14)),
    }


async def _settings_payload(db: AsyncSession, tenant_id: uuid.UUID, origin: str) -> dict[str, Any]:
    slug = await _ensure_slug(db, tenant_id)
    cfg = await published_config(db)
    brand_color = (
        cfg.storefront.brand_color
        if cfg.storefront and cfg.storefront.brand_color
        else DEFAULT_BRAND_COLOR
    )
    settings = await _read_settings_row(db)
    menu_url = f"{origin}/s/{slug}"
    table_rows = (
        await db.execute(
            text("select id, name from dining_tables where deleted_at is null order by sort, name")
        )
    ).all()
    tables = [
        {
            "id": str(t.id),
            "name": clean_text(str(t.name)),
            "url": f"{menu_url}?table={t.id}",
            "qr_svg": qr_svg(f"{menu_url}?table={t.id}"),
        }
        for t in table_rows
    ]
    return {
        "slug": slug,
        **settings,
        "brand_color": brand_color,
        "url": menu_url,
        "qr_svg": qr_svg(menu_url),
        "tables": tables,
    }


@router.get("/settings")
async def get_storefront_settings(ctx: Member, request: Request) -> dict[str, Any]:
    return await _settings_payload(ctx.db, ctx.principal.tenant_id, _public_origin(request))


@router.put("/settings")
async def update_storefront_settings(
    body: StorefrontSettingsIn, ctx: Editor, request: Request
) -> dict[str, Any]:
    slug = body.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise AppError("STOREFRONT_SLUG_INVALID", status_code=422)
    if (body.opens is None) != (body.closes is None):
        raise AppError("STOREFRONT_HOURS_INVALID", status_code=422)
    if body.opens is not None and body.closes is not None:
        bad_open = not HHMM_RE.match(body.opens)
        bad_close = not HHMM_RE.match(body.closes)
        if bad_open or bad_close or body.opens == body.closes:
            raise AppError("STOREFRONT_HOURS_INVALID", status_code=422)
    note = clean_text(body.welcome_note)[:200]

    taken = (
        await ctx.db.execute(
            text("select 1 from tenants where slug=:s and id<>:id"),
            {"s": slug, "id": ctx.principal.tenant_id},
        )
    ).first()
    if taken is not None:
        raise AppError("STOREFRONT_SLUG_TAKEN", status_code=409)

    try:
        await ctx.db.execute(
            text("update tenants set slug=:s, updated_at=now() where id=:id"),
            {"s": slug, "id": ctx.principal.tenant_id},
        )
    except IntegrityError as exc:
        raise AppError("STOREFRONT_SLUG_TAKEN", status_code=409) from exc

    await ctx.db.execute(
        text(
            """
            insert into storefront_settings (
              tenant_id, enabled, opens, closes, cutoff_minutes,
              eastern_digits, welcome_note, bookings_enabled,
              booking_slot_minutes, booking_advance_days, updated_at
            )
            values (:t, :e, :o, :c, :cut, :east, :w, :be, :bsm, :bad, now())
            on conflict (tenant_id) do update set
              enabled = excluded.enabled,
              opens = excluded.opens,
              closes = excluded.closes,
              cutoff_minutes = excluded.cutoff_minutes,
              eastern_digits = excluded.eastern_digits,
              welcome_note = excluded.welcome_note,
              bookings_enabled = excluded.bookings_enabled,
              booking_slot_minutes = excluded.booking_slot_minutes,
              booking_advance_days = excluded.booking_advance_days,
              updated_at = now()
            """
        ),
        {
            "t": ctx.principal.tenant_id,
            "e": body.enabled,
            "o": body.opens,
            "c": body.closes,
            "cut": body.cutoff_minutes,
            "east": body.eastern_digits,
            "w": note,
            "be": body.bookings_enabled,
            "bsm": body.booking_slot_minutes,
            "bad": body.booking_advance_days,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="storefront.updated",
        entity="storefront_settings",
        after={
            "slug": slug,
            "enabled": body.enabled,
            "opens": body.opens,
            "closes": body.closes,
            "cutoff_minutes": body.cutoff_minutes,
            "eastern_digits": body.eastern_digits,
        },
    )
    return await _settings_payload(ctx.db, ctx.principal.tenant_id, _public_origin(request))


async def resolve_public_tenant(
    db: AsyncSession, slug: str
) -> tuple[uuid.UUID, Any, dict[str, Any]]:
    """Find active tenant by `slug`, bind RLS to `tenant_id`, and verify storefront is enabled."""
    clean_slug = slug.strip().lower()
    if not SLUG_RE.match(clean_slug):
        raise AppError("NOT_FOUND", status_code=404)
    tenant = (
        await db.execute(
            text(
                "select id, name, business_type, settings from tenants "
                "where slug=:s and deleted_at is null and status='active'"
            ),
            {"s": clean_slug},
        )
    ).first()
    if tenant is None:
        raise AppError("NOT_FOUND", status_code=404)
    tenant_id = uuid.UUID(str(tenant.id))
    await bind_tenant(db, tenant_id)
    settings = await _read_settings_row(db)
    if not settings["enabled"]:
        raise AppError("NOT_FOUND", status_code=404)
    return tenant_id, tenant, settings


def _order_categories(
    categories: list[dict[str, Any]], section_order: list[str]
) -> list[dict[str, Any]]:
    rank = {cid: idx for idx, cid in enumerate(section_order)}
    return sorted(
        categories,
        key=lambda c: (0, rank[c["id"]]) if c["id"] in rank else (1, c["sort"], c["name"]),
    )


@router.get("/public/{slug}", dependencies=[Depends(public())])
async def get_public_storefront(
    slug: str,
    request: Request,
    db: UserDb,
    table: Annotated[uuid.UUID | None, Query()] = None,
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_read:{_client_ip(request)}", limit=120, window_s=60)
    tenant_id, tenant, settings = await resolve_public_tenant(db, slug)
    cfg = await published_config(db)
    brand_color = (
        cfg.storefront.brand_color
        if cfg.storefront and cfg.storefront.brand_color
        else DEFAULT_BRAND_COLOR
    )
    section_order = (
        list(cfg.storefront.section_order)
        if cfg.storefront and cfg.storefront.section_order
        else []
    )
    tenant_settings = (
        tenant.settings
        if isinstance(tenant.settings, dict)
        else json.loads(tenant.settings or "{}")
    )
    prices_include_vat = bool(tenant_settings.get("prices_include_vat", True))
    has_logo = (await _storage(request).get(tenant_key(tenant_id, "branding/logo.png"))) is not None
    open_now, accepting_orders = operating_status(
        settings["opens"], settings["closes"], settings["cutoff_minutes"]
    )

    # Allowed custom fields on the product entity for the `storefront` surface.
    product_entity = next((e for e in live(cfg.entities) if e.key == "product"), None)
    core_keys = {"name", "price", "category", "available"}
    visible_fields = [
        f
        for f in (live(product_entity.fields) if product_entity else [])
        if not f.hidden and "storefront" in f.show_in and f.key not in core_keys
    ]
    field_meta = {f.key: (clean_text(f.label), f.type) for f in visible_fields}

    cat_rows = (
        await db.execute(
            text(
                "select id, name, sort from categories where deleted_at is null order by sort, name"
            )
        )
    ).all()
    categories = _order_categories(
        [{"id": str(c.id), "name": clean_text(str(c.name)), "sort": int(c.sort)} for c in cat_rows],
        section_order,
    )

    prod_rows = (
        await db.execute(
            text(
                "select id, category_id, name, kind, price, tax_bp, attrs "
                "from products where deleted_at is null and available = true "
                "order by sort, name"
            )
        )
    ).all()
    products: list[dict[str, Any]] = []
    for p in prod_rows:
        raw_attrs = p.attrs if isinstance(p.attrs, dict) else json.loads(p.attrs or "{}")
        image_id: str | None = None
        details: list[dict[str, str]] = []
        for fkey, (flabel, ftype) in field_meta.items():
            val = raw_attrs.get(fkey)
            if val is None or val == "":
                continue
            if ftype == "image" and isinstance(val, str):
                try:
                    image_id = str(uuid.UUID(val))
                except ValueError:
                    pass
            elif isinstance(val, (str, int, float)):
                cleaned = clean_text(str(val))
                if cleaned:
                    details.append({"key": fkey, "label": flabel, "value": cleaned})
        products.append(
            {
                "id": str(p.id),
                "category_id": str(p.category_id) if p.category_id else None,
                "name": clean_text(str(p.name)),
                "kind": str(p.kind),
                "price": int(p.price),
                "tax_bp": int(p.tax_bp),
                "image_url": (
                    f"/api/v1/storefront/public/{slug.strip().lower()}/media/{image_id}"
                    if image_id
                    else None
                ),
                "details": details,
            }
        )

    promo_rows = (
        await db.execute(
            text("select * from promotions where active = true order by created_at desc")
        )
    ).all()
    promotions = [promotion_terms(r) for r in promo_rows]

    bound_table: dict[str, str] | None = None
    if table is not None:
        trow = (
            await db.execute(
                text("select id, name from dining_tables where id=:id and deleted_at is null"),
                {"id": table},
            )
        ).first()
        if trow is not None:
            bound_table = {"id": str(trow.id), "name": clean_text(str(trow.name))}

    prof = profile(str(tenant.business_type))
    service_shop = prof.get("kind") == "service"
    clean_slug = slug.strip().lower()
    logo_url = f"/api/v1/storefront/public/{clean_slug}/logo" if has_logo else None
    return {
        "shop": {
            "slug": clean_slug,
            "name": clean_text(str(tenant.name)),
            "business_type": str(tenant.business_type),
            "business_type_name": business_types().get(str(tenant.business_type), ""),
            "brand_color": brand_color,
            "has_logo": has_logo,
            "logo_url": logo_url,
            "prices_include_vat": prices_include_vat,
            "eastern_digits": settings["eastern_digits"],
            "welcome_note": settings["welcome_note"],
            "opens": settings["opens"],
            "closes": settings["closes"],
            "cutoff_minutes": settings["cutoff_minutes"],
            "open_now": open_now,
            "accepting_orders": accepting_orders,
            "item_singular": "خدمة" if service_shop else "منتج",
            "item_plural": "خدمات" if service_shop else "منتجات",
        },
        "categories": [{"id": c["id"], "name": c["name"]} for c in categories],
        "products": products,
        "promotions": promotions,
        "table": bound_table,
    }


@router.get("/public/{slug}/logo", dependencies=[Depends(public())])
async def get_public_logo(slug: str, request: Request, db: UserDb) -> Response:
    await enforce(limiter_of(request), f"sf_asset:{_client_ip(request)}", limit=180, window_s=60)
    tenant_id, _, _ = await resolve_public_tenant(db, slug)
    png = await _storage(request).get(tenant_key(tenant_id, "branding/logo.png"))
    if png is None:
        raise AppError("NOT_FOUND", status_code=404)
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=300"})


@router.get("/public/{slug}/media/{media_id}", dependencies=[Depends(public())])
async def get_public_media(
    slug: str, media_id: uuid.UUID, request: Request, db: UserDb
) -> Response:
    await enforce(limiter_of(request), f"sf_asset:{_client_ip(request)}", limit=300, window_s=60)
    tenant_id, _, _ = await resolve_public_tenant(db, slug)
    # Only serve images referenced by an available product of this shop.
    referenced = (
        await db.execute(
            text(
                "select 1 from products "
                "where deleted_at is null and available = true and attrs::text like :needle "
                "limit 1"
            ),
            {"needle": f"%{media_id}%"},
        )
    ).first()
    if referenced is None:
        raise AppError("NOT_FOUND", status_code=404)
    png = await _storage(request).get(tenant_key(tenant_id, f"media/{media_id}.png"))
    if png is None:
        raise AppError("NOT_FOUND", status_code=404)
    return Response(
        png,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )
