"""Hardware devices router (M17): CRUD, pairing code, raster print, drawer & scale."""

from __future__ import annotations

import json
import secrets
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import record as audit_record
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.devices.bridge import get_device_bridge
from app.devices.raster import (
    ReceiptLine,
    ReceiptRenderData,
    bitmap_to_png_b64,
    render_receipt_bitmap,
    to_escpos_raster_bytes,
)

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])

DeviceKind = Literal["receipt_printer", "kitchen_printer", "label_printer", "cash_drawer", "scale"]
ConnectionType = Literal["bridge_network", "bridge_usb", "bridge_serial", "fake"]
DeviceStatus = Literal["connected", "disconnected"]


class DeviceCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: DeviceKind
    connection_type: ConnectionType = "fake"
    address: str = Field(default="fake://device", max_length=200)
    paper_width_mm: Literal[58, 80] = 80
    branch_id: UUID | None = None
    is_default: bool = False


class DevicePatchIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    connection_type: ConnectionType | None = None
    address: str | None = Field(default=None, max_length=200)
    paper_width_mm: Literal[58, 80] | None = None
    branch_id: UUID | None = None
    is_default: bool | None = None
    status: DeviceStatus | None = None


class ReceiptLineIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    qty_label: str = Field(min_length=1, max_length=40)
    total_label: str = Field(min_length=1, max_length=40)


class PrintReceiptIn(BaseModel):
    device_id: UUID | None = None
    invoice_number: str = Field(default="INV-0001", max_length=60)
    issued_at: str = Field(default="", max_length=60)
    lines: list[ReceiptLineIn] = Field(default_factory=list)
    subtotal_label: str = Field(default="0.00 ر.س", max_length=40)
    vat_label: str = Field(default="0.00 ر.س", max_length=40)
    total_label: str = Field(default="0.00 ر.س", max_length=40)
    qr_payload: str = Field(default="", max_length=1000)
    footer: str = Field(default="شكرًا لزيارتكم", max_length=200)


class OpenDrawerIn(BaseModel):
    device_id: UUID | None = None
    sale_id: UUID | None = None
    reason: str = Field(default="", max_length=200)


class ScaleReadIn(BaseModel):
    device_id: UUID | None = None
    unit_price_halalas: int = Field(default=0, ge=0, le=10_000_000)


def _gen_pairing_code() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


def _serialize_device(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "branch_id": str(row.branch_id) if row.branch_id else None,
        "name": row.name,
        "kind": row.kind,
        "connection_type": row.connection_type,
        "address": row.address,
        "paper_width_mm": int(row.paper_width_mm),
        "pairing_code": row.pairing_code,
        "is_default": bool(row.is_default),
        "status": row.status,
        "created_at": row.created_at.isoformat(),
    }


async def _pick_device(ctx: TenantContext, device_id: UUID | None, kinds: tuple[str, ...]) -> Any:
    if device_id is not None:
        row = (
            await ctx.db.execute(
                text("select id, name, kind, address, paper_width_mm from devices where id = :id"),
                {"id": device_id},
            )
        ).first()
        if row is None:
            raise AppError("NOT_FOUND", status_code=404)
        return row
    row = (
        await ctx.db.execute(
            text(
                "select id, name, kind, address, paper_width_mm "
                "from devices where kind = any(:kinds) "
                "order by is_default desc, created_at desc limit 1"
            ),
            {"kinds": list(kinds)},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def _log_job(
    ctx: TenantContext,
    *,
    device_id: UUID,
    job_type: str,
    status: str,
    payload: dict[str, Any],
    result: dict[str, Any],
) -> str:
    job_id = uuid7()
    await ctx.db.execute(
        text(
            """
            insert into device_jobs (
              id, tenant_id, device_id, job_type, status, payload_json, result_json, created_by
            )
            values (
              :id, :tid, :did, :jtype, :status, cast(:payload as jsonb), cast(:res as jsonb), :uid
            )
            """
        ),
        {
            "id": job_id,
            "tid": ctx.principal.tenant_id,
            "did": device_id,
            "jtype": job_type,
            "status": status,
            "payload": json.dumps(payload),
            "res": json.dumps(result),
            "uid": ctx.principal.user_id,
        },
    )
    return str(job_id)


@router.get("")
async def list_devices(
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(
            text(
                "select id, branch_id, name, kind, connection_type, address, "
                "paper_width_mm, pairing_code, is_default, status, created_at "
                "from devices order by is_default desc, created_at desc"
            )
        )
    ).all()
    return {"items": [_serialize_device(r) for r in rows]}


@router.post("", status_code=201)
async def create_device(
    body: DeviceCreateIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    dev_id = uuid7()
    code = _gen_pairing_code()
    if body.is_default:
        await ctx.db.execute(
            text("update devices set is_default = false where kind = :kind"),
            {"kind": body.kind},
        )
    row = (
        await ctx.db.execute(
            text(
                """
                insert into devices (
                  id, tenant_id, branch_id, name, kind, connection_type,
                  address, paper_width_mm, pairing_code, is_default, status
                )
                values (
                  :id, :tid, :bid, :name, :kind, :conn,
                  :addr, :pw, :code, :def, 'connected'
                )
                returning id, branch_id, name, kind, connection_type, address,
                          paper_width_mm, pairing_code, is_default, status, created_at
                """
            ),
            {
                "id": dev_id,
                "tid": ctx.principal.tenant_id,
                "bid": body.branch_id,
                "name": body.name.strip(),
                "kind": body.kind,
                "conn": body.connection_type,
                "addr": body.address.strip(),
                "pw": body.paper_width_mm,
                "code": code,
                "def": body.is_default,
            },
        )
    ).one()
    await audit_record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="device.created",
        entity="devices",
        entity_id=dev_id,
        after={"name": body.name.strip(), "kind": body.kind},
        source="user",
    )
    return _serialize_device(row)


@router.post("/print-receipt")
async def print_receipt(
    body: PrintReceiptIn,
    ctx: Annotated[TenantContext, Depends(require("pos.sell"))],
) -> dict[str, Any]:
    dev = await _pick_device(
        ctx, body.device_id, ("receipt_printer", "kitchen_printer", "label_printer")
    )
    tenant = (
        await ctx.db.execute(
            text("select name, vat_number from tenants where id = :tid"),
            {"tid": ctx.principal.tenant_id},
        )
    ).first()
    shop_name = tenant.name if tenant else "رِواق"
    vat_number = tenant.vat_number if tenant and tenant.vat_number else ""
    pw: Literal[58, 80] = 58 if int(dev.paper_width_mm) == 58 else 80
    img = render_receipt_bitmap(
        ReceiptRenderData(
            shop_name=shop_name,
            branch_name="",
            vat_number=vat_number,
            invoice_number=body.invoice_number,
            issued_at=body.issued_at,
            lines=[
                ReceiptLine(name=it.name, qty_label=it.qty_label, total_label=it.total_label)
                for it in body.lines
            ],
            subtotal_label=body.subtotal_label,
            vat_label=body.vat_label,
            total_label=body.total_label,
            qr_payload=body.qr_payload,
            footer=body.footer,
        ),
        paper_width_mm=pw,
    )
    raw = to_escpos_raster_bytes(img)
    res = get_device_bridge().send_raster(dev.address, raw, paper_width_mm=pw)
    job_id = await _log_job(
        ctx,
        device_id=dev.id,
        job_type="print_receipt",
        status="completed" if res.ok else "failed",
        payload={"invoice_number": body.invoice_number},
        result={"ok": res.ok, "bytes_sent": res.bytes_sent, "message": res.message},
    )
    if not res.ok:
        raise AppError("DEVICE_OFFLINE", status_code=502)
    return {
        "ok": True,
        "job_id": job_id,
        "bytes_sent": res.bytes_sent,
        "preview_png_b64": bitmap_to_png_b64(img),
    }


@router.post("/open-drawer")
async def open_drawer(
    body: OpenDrawerIn,
    ctx: Annotated[TenantContext, Depends(require("pos.sell"))],
) -> dict[str, Any]:
    if body.sale_id is None and "pos.open_drawer" not in ctx.principal.permissions:
        raise AppError("PERMISSION_DENIED", status_code=403)
    dev = await _pick_device(ctx, body.device_id, ("cash_drawer", "receipt_printer"))
    res = get_device_bridge().open_drawer(dev.address)
    job_id = await _log_job(
        ctx,
        device_id=dev.id,
        job_type="open_drawer",
        status="completed" if res.ok else "failed",
        payload={"sale_id": str(body.sale_id) if body.sale_id else None, "reason": body.reason},
        result={"ok": res.ok, "bytes_sent": res.bytes_sent},
    )
    await audit_record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="drawer.opened",
        entity="devices",
        entity_id=dev.id,
        after={"reason": body.reason, "sale_id": str(body.sale_id) if body.sale_id else None},
        source="user",
    )
    if not res.ok:
        raise AppError("DEVICE_OFFLINE", status_code=502)
    return {"ok": True, "job_id": job_id, "bytes_sent": res.bytes_sent}


@router.post("/scale/read")
async def read_scale(
    body: ScaleReadIn,
    ctx: Annotated[TenantContext, Depends(require("pos.sell"))],
) -> dict[str, Any]:
    dev = await _pick_device(ctx, body.device_id, ("scale",))
    res = get_device_bridge().read_scale(dev.address)
    grams = int(res.weight_grams or 0)
    total_halalas = int(
        (Decimal(body.unit_price_halalas) * Decimal(grams) / Decimal(1000)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    job_id = await _log_job(
        ctx,
        device_id=dev.id,
        job_type="read_scale",
        status="completed" if res.ok else "failed",
        payload={"unit_price_halalas": body.unit_price_halalas},
        result={"ok": res.ok, "weight_grams": grams, "total_halalas": total_halalas},
    )
    if not res.ok:
        raise AppError("DEVICE_OFFLINE", status_code=502)
    return {
        "ok": True,
        "job_id": job_id,
        "weight_grams": grams,
        "qty_milli": grams,
        "total_halalas": total_halalas,
    }


@router.post("/{device_id}/test-print")
async def test_print_device(
    device_id: UUID,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    dev = await _pick_device(
        ctx, device_id, ("receipt_printer", "kitchen_printer", "label_printer")
    )
    tenant = (
        await ctx.db.execute(
            text("select name, vat_number from tenants where id = :tid"),
            {"tid": ctx.principal.tenant_id},
        )
    ).first()
    pw: Literal[58, 80] = 58 if int(dev.paper_width_mm) == 58 else 80
    img = render_receipt_bitmap(
        ReceiptRenderData(
            shop_name=tenant.name if tenant else "رِواق",
            branch_name="اختبار الطباعة النقطية",
            vat_number=tenant.vat_number if tenant and tenant.vat_number else "300000000000003",
            invoice_number="TEST-001",
            issued_at="اختبار",
            lines=[
                ReceiptLine(name="قهوة عربية", qty_label="1", total_label="15.00 ر.س"),
            ],
            subtotal_label="13.04 ر.س",
            vat_label="1.96 ر.س",
            total_label="15.00 ر.س",
            qr_payload="RIWAQ_TEST_PRINT",
            footer="طباعة تجريبية ناجحة",
        ),
        paper_width_mm=pw,
    )
    raw = to_escpos_raster_bytes(img)
    res = get_device_bridge().send_raster(dev.address, raw, paper_width_mm=pw)
    job_id = await _log_job(
        ctx,
        device_id=dev.id,
        job_type="print_test",
        status="completed" if res.ok else "failed",
        payload={"device_name": dev.name},
        result={"ok": res.ok, "bytes_sent": res.bytes_sent, "message": res.message},
    )
    if not res.ok:
        raise AppError("DEVICE_OFFLINE", status_code=502)
    return {
        "ok": True,
        "job_id": job_id,
        "bytes_sent": res.bytes_sent,
        "preview_png_b64": bitmap_to_png_b64(img),
    }


@router.patch("/{device_id}")
async def update_device(
    device_id: UUID,
    body: DevicePatchIn,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    existing = (
        await ctx.db.execute(
            text(
                "select id, kind, name, connection_type, address, paper_width_mm, "
                "branch_id, is_default, status from devices where id = :id"
            ),
            {"id": device_id},
        )
    ).first()
    if existing is None:
        raise AppError("NOT_FOUND", status_code=404)
    if body.is_default:
        await ctx.db.execute(
            text("update devices set is_default = false where kind = :kind and id <> :id"),
            {"kind": existing.kind, "id": device_id},
        )
    pw = body.paper_width_mm if body.paper_width_mm is not None else existing.paper_width_mm
    bid = body.branch_id if "branch_id" in body.model_fields_set else existing.branch_id
    row = (
        await ctx.db.execute(
            text(
                """
                update devices
                set name = :name,
                    connection_type = :conn,
                    address = :addr,
                    paper_width_mm = :pw,
                    branch_id = :bid,
                    is_default = :def,
                    status = :status,
                    updated_at = now()
                where id = :id
                returning id, branch_id, name, kind, connection_type, address,
                          paper_width_mm, pairing_code, is_default, status, created_at
                """
            ),
            {
                "id": device_id,
                "name": body.name.strip() if body.name is not None else existing.name,
                "conn": body.connection_type or existing.connection_type,
                "addr": body.address.strip() if body.address is not None else existing.address,
                "pw": pw,
                "bid": bid,
                "def": body.is_default if body.is_default is not None else existing.is_default,
                "status": body.status or existing.status,
            },
        )
    ).one()
    await audit_record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="device.updated",
        entity="devices",
        entity_id=device_id,
        after={"name": row.name, "paper_width_mm": int(row.paper_width_mm)},
        source="user",
    )
    return _serialize_device(row)


@router.delete("/{device_id}", status_code=204)
async def delete_device(
    device_id: UUID,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> Response:
    deleted = (
        await ctx.db.execute(
            text("delete from devices where id = :id returning id"),
            {"id": device_id},
        )
    ).first()
    if deleted is None:
        raise AppError("NOT_FOUND", status_code=404)
    await audit_record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="device.deleted",
        entity="devices",
        entity_id=device_id,
        source="user",
    )
    return Response(status_code=204)


@router.post("/{device_id}/pairing-code")
async def regenerate_pairing_code(
    device_id: UUID,
    ctx: Annotated[TenantContext, Depends(require("settings.edit"))],
) -> dict[str, Any]:
    code = _gen_pairing_code()
    row = (
        await ctx.db.execute(
            text(
                "update devices set pairing_code = :code, updated_at = now() "
                "where id = :id "
                "returning id, branch_id, name, kind, connection_type, address, "
                "paper_width_mm, pairing_code, is_default, status, created_at"
            ),
            {"id": device_id, "code": code},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return _serialize_device(row)
