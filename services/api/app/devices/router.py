"""Hardware devices router (M17): CRUD, pairing code, raster print, drawer & scale."""

from __future__ import annotations

import secrets
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import record as audit_record
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7

router = APIRouter(prefix="/api/v1/devices", tags=["devices"])

DeviceKind = Literal[
    "receipt_printer", "kitchen_printer", "label_printer", "cash_drawer", "scale"
]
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
