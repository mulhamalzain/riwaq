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
from app.core.ids import uuid7
from app.core.ratelimit import enforce
from app.core.storage import Storage, tenant_key
from app.db.tenancy import bind_tenant
from app.pos.promotions import terms as promotion_terms
from app.storefront.prayer import SAUDI_CITIES, active_prayer_pause
from app.zatca.service import qr_svg

router = APIRouter(prefix="/api/v1/storefront", tags=["storefront"])
manifest_router = APIRouter(prefix="/api/v1/public/s", tags=["storefront"])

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
    curbside_enabled: bool = False
    prayer_pause_enabled: bool = False
    prayer_city: str = Field(default="riyadh", max_length=30)
    prayer_pause_minutes: int = Field(default=20, ge=10, le=45)
    ramadan_mode_enabled: bool = False
    ramadan_opens: str | None = None
    ramadan_closes: str | None = None
    ramadan_category_ids: list[str] = Field(default_factory=list, max_length=50)


class DeliveryZoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    fee_halalas: int = Field(default=0, ge=0, le=100_000)
    min_order_halalas: int = Field(default=0, ge=0, le=1_000_000)
    active: bool = True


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
            "curbside_enabled": False,
            "prayer_pause_enabled": False,
            "prayer_city": "riyadh",
            "prayer_pause_minutes": 20,
            "ramadan_mode_enabled": False,
            "ramadan_opens": None,
            "ramadan_closes": None,
            "ramadan_category_ids": [],
        }
    raw_rcats = getattr(row, "ramadan_category_ids", [])
    rcats = raw_rcats if isinstance(raw_rcats, list) else json.loads(raw_rcats or "[]")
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
        "curbside_enabled": bool(getattr(row, "curbside_enabled", False)),
        "prayer_pause_enabled": bool(getattr(row, "prayer_pause_enabled", False)),
        "prayer_city": str(getattr(row, "prayer_city", "riyadh")),
        "prayer_pause_minutes": int(getattr(row, "prayer_pause_minutes", 20)),
        "ramadan_mode_enabled": bool(getattr(row, "ramadan_mode_enabled", False)),
        "ramadan_opens": getattr(row, "ramadan_opens", None),
        "ramadan_closes": getattr(row, "ramadan_closes", None),
        "ramadan_category_ids": [str(x) for x in rcats],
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
              booking_slot_minutes, booking_advance_days,
              curbside_enabled, prayer_pause_enabled, prayer_city,
              prayer_pause_minutes, ramadan_mode_enabled, ramadan_opens,
              ramadan_closes, ramadan_category_ids, updated_at
            )
            values (
              :t, :e, :o, :c, :cut, :east, :w, :be, :bsm, :bad,
              :curb, :ppe, :pcity, :ppm, :rme, :ro, :rc, cast(:rcats as jsonb), now()
            )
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
              curbside_enabled = excluded.curbside_enabled,
              prayer_pause_enabled = excluded.prayer_pause_enabled,
              prayer_city = excluded.prayer_city,
              prayer_pause_minutes = excluded.prayer_pause_minutes,
              ramadan_mode_enabled = excluded.ramadan_mode_enabled,
              ramadan_opens = excluded.ramadan_opens,
              ramadan_closes = excluded.ramadan_closes,
              ramadan_category_ids = excluded.ramadan_category_ids,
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
            "curb": body.curbside_enabled,
            "ppe": body.prayer_pause_enabled,
            "pcity": body.prayer_city if body.prayer_city in SAUDI_CITIES else "riyadh",
            "ppm": body.prayer_pause_minutes,
            "rme": body.ramadan_mode_enabled,
            "ro": body.ramadan_opens,
            "rc": body.ramadan_closes,
            "rcats": json.dumps(body.ramadan_category_ids),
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
    eff_opens = (
        settings["ramadan_opens"]
        if settings["ramadan_mode_enabled"] and settings["ramadan_opens"]
        else settings["opens"]
    )
    eff_closes = (
        settings["ramadan_closes"]
        if settings["ramadan_mode_enabled"] and settings["ramadan_closes"]
        else settings["closes"]
    )
    open_now, accepting_orders = operating_status(eff_opens, eff_closes, settings["cutoff_minutes"])
    prayer_paused, pause_reason, reopens_at = (
        active_prayer_pause(settings["prayer_city"], settings["prayer_pause_minutes"])
        if settings["prayer_pause_enabled"]
        else (False, None, None)
    )
    if prayer_paused:
        accepting_orders = False
    zone_rows = (
        await db.execute(
            text(
                "select id, name, fee_halalas, min_order_halalas from delivery_zones "
                "where active = true order by name"
            )
        )
    ).all()
    delivery_zones = [
        {
            "id": str(z.id),
            "name": clean_text(str(z.name)),
            "fee_halalas": int(z.fee_halalas),
            "min_order_halalas": int(z.min_order_halalas),
        }
        for z in zone_rows
    ]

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
            "opens": eff_opens,
            "closes": eff_closes,
            "cutoff_minutes": settings["cutoff_minutes"],
            "open_now": open_now,
            "accepting_orders": accepting_orders,
            "prayer_paused": prayer_paused,
            "pause_reason": pause_reason,
            "reopens_at": reopens_at,
            "ramadan_mode_enabled": settings["ramadan_mode_enabled"],
            "curbside_enabled": settings["curbside_enabled"],
            "item_singular": "خدمة" if service_shop else "منتج",
            "item_plural": "خدمات" if service_shop else "منتجات",
        },
        "categories": [{"id": c["id"], "name": c["name"]} for c in categories],
        "products": products,
        "promotions": promotions,
        "delivery_zones": delivery_zones,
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


@router.get("/delivery-zones")
async def list_delivery_zones(ctx: Member) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(
            text(
                "select id, name, fee_halalas, min_order_halalas, active "
                "from delivery_zones order by name"
            )
        )
    ).all()
    return {
        "items": [
            {
                "id": str(r.id),
                "name": r.name,
                "fee_halalas": int(r.fee_halalas),
                "min_order_halalas": int(r.min_order_halalas),
                "active": bool(r.active),
            }
            for r in rows
        ]
    }


@router.post("/delivery-zones", status_code=201)
async def create_delivery_zone(body: DeliveryZoneIn, ctx: Editor) -> dict[str, Any]:
    name = clean_text(body.name)
    if not name:
        raise AppError("VALIDATION_ERROR", status_code=422)
    zid = uuid7()
    await ctx.db.execute(
        text(
            "insert into delivery_zones "
            "(id, tenant_id, name, fee_halalas, min_order_halalas, active) "
            "values (:id, :t, :n, :f, :m, :a)"
        ),
        {
            "id": zid,
            "t": ctx.principal.tenant_id,
            "n": name,
            "f": body.fee_halalas,
            "m": body.min_order_halalas,
            "a": body.active,
        },
    )
    return {
        "id": str(zid),
        "name": name,
        "fee_halalas": body.fee_halalas,
        "min_order_halalas": body.min_order_halalas,
        "active": body.active,
    }


@router.delete("/delivery-zones/{zone_id}", status_code=204)
async def delete_delivery_zone(zone_id: uuid.UUID, ctx: Editor) -> None:
    res = await ctx.db.execute(text("delete from delivery_zones where id=:id"), {"id": zone_id})
    if res.rowcount == 0:  # type: ignore[attr-defined]
        raise AppError("NOT_FOUND", status_code=404)


@manifest_router.get("/{slug}/manifest.webmanifest", dependencies=[Depends(public())])
async def get_storefront_manifest(slug: str, request: Request, db: UserDb) -> Response:
    await enforce(limiter_of(request), f"sf_asset:{_client_ip(request)}", limit=120, window_s=60)
    tenant_id, tenant, _ = await resolve_public_tenant(db, slug)
    cfg = await published_config(db)
    brand_color = (
        cfg.storefront.brand_color
        if cfg.storefront and cfg.storefront.brand_color
        else DEFAULT_BRAND_COLOR
    )
    clean_slug = slug.strip().lower()
    name = clean_text(str(tenant.name))
    has_logo = (await _storage(request).get(tenant_key(tenant_id, "branding/logo.png"))) is not None
    icons = (
        [
            {
                "src": f"/api/v1/storefront/public/{clean_slug}/logo",
                "sizes": "512x512",
                "type": "image/png",
            }
        ]
        if has_logo
        else []
    )
    manifest = {
        "name": name,
        "short_name": name[:24],
        "start_url": f"/s/{clean_slug}",
        "scope": f"/s/{clean_slug}",
        "display": "standalone",
        "dir": "rtl",
        "lang": "ar",
        "theme_color": brand_color,
        "background_color": "#FAF8F4",
        "icons": icons,
    }
    return Response(
        json.dumps(manifest, ensure_ascii=False),
        media_type="application/manifest+json",
    )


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
