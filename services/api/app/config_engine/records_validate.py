"""Validate custom-record data against the entity's field definitions (PRD 9.3).

Returns the cleaned data or raises AppError(VALIDATION_ERROR) with Arabic messages keyed
by field. Money is integer halalas; dates are ISO 8601; plates follow the Saudi format."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Any

from app.config_engine.models import Entity, FieldModel
from app.config_engine.validate import live
from app.core.errors import AppError
from app.core.messages import VALIDATION_MESSAGES as M

_PHONE = re.compile(r"^05\d{8}$")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
# Saudi plate: up to 3 Arabic letters (spaces allowed) and 1-4 digits.
_PLATE = re.compile(r"^(?:[ء-ي]\s?){1,3}\s?\d{1,4}$")
_TEXT_DEFAULT_MAX = {"short_text": 200, "long_text": 5000}


class _BadValueError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message


def _num(value: Any, f: FieldModel) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _BadValueError(M["invalid"])
    if f.min is not None and value < f.min:
        raise _BadValueError(M["greater_than_equal"].format(min=f.min))
    if f.max is not None and value > f.max:
        raise _BadValueError(M["less_than_equal"].format(max=f.max))
    return value


def _iso(value: Any, kind: type) -> str:
    if not isinstance(value, str):
        raise _BadValueError(M["invalid"])
    try:
        parsed = kind.fromisoformat(value)  # type: ignore[attr-defined]
    except ValueError as exc:
        raise _BadValueError(M["invalid"]) from exc
    if kind is datetime and parsed.tzinfo is None:
        raise _BadValueError(M["invalid"])  # store unambiguous instants only (UTC internally)
    return value


def _clean(f: FieldModel, value: Any) -> Any:  # noqa: C901 - one branch per field type
    t = f.type
    if t in ("short_text", "long_text", "signature", "image", "file"):
        if not isinstance(value, str):
            raise _BadValueError(M["invalid"])
        limit = f.max_length or _TEXT_DEFAULT_MAX.get(t, 200_000)
        if len(value) > limit:
            raise _BadValueError(M["too_long"].format(max=limit))
        return value.strip() if t in _TEXT_DEFAULT_MAX else value
    if t in ("number", "percent"):
        if t == "percent" and isinstance(value, int | float) and not 0 <= value <= 100:
            raise _BadValueError(M["invalid"])
        return _num(value, f)
    if t == "money":
        if isinstance(value, bool) or not isinstance(value, int):
            raise _BadValueError(M["integer_halalas"])
        return int(_num(value, f))
    if t == "rating":
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            raise _BadValueError(M["rating"])
        return value
    if t == "boolean":
        if not isinstance(value, bool):
            raise _BadValueError(M["invalid"])
        return value
    if t == "date":
        return _iso(value, date)
    if t == "time":
        return _iso(value, time)
    if t == "datetime":
        return _iso(value, datetime)
    if t == "select":
        if value not in {o.value for o in f.options or []}:
            raise _BadValueError(M["option"])
        return value
    if t == "multiselect":
        allowed = {o.value for o in f.options or []}
        if not isinstance(value, list) or not set(value) <= allowed:
            raise _BadValueError(M["option"])
        return sorted(set(value))
    if t == "phone":
        if not isinstance(value, str) or not _PHONE.match(value):
            raise _BadValueError(M["phone"])
        return value
    if t == "email":
        if not isinstance(value, str) or not _EMAIL.match(value.strip().lower()):
            raise _BadValueError(M["email"])
        return value.strip().lower()
    if t == "color":
        if not isinstance(value, str) or not _COLOR.match(value):
            raise _BadValueError(M["color"])
        return value.upper()
    if t == "plate_sa":
        if not isinstance(value, str) or not _PLATE.match(value.strip()):
            raise _BadValueError(M["plate_sa"])
        return re.sub(r"\s+", " ", value.strip())
    if t == "location":
        if isinstance(value, str) and 0 < len(value) <= 300:
            return value
        if isinstance(value, dict) and set(value) == {"lat", "lng"}:
            lat, lng = value["lat"], value["lng"]
            if all(isinstance(v, int | float) and not isinstance(v, bool) for v in (lat, lng)) and (
                -90 <= lat <= 90 and -180 <= lng <= 180
            ):
                return {"lat": lat, "lng": lng}
        raise _BadValueError(M["invalid"])
    if t == "relation":
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f-]{36}", value):
            raise _BadValueError(M["relation"])
        return value  # existence is checked by the caller (needs the database)
    if t == "measurements":
        parts = {p.value for p in f.measurement_parts or []}
        if not isinstance(value, dict) or not set(value) <= parts:
            raise _BadValueError(M["invalid"])
        for v in value.values():
            if isinstance(v, bool) or not isinstance(v, int | float) or v < 0:
                raise _BadValueError(M["invalid"])
        return value
    raise _BadValueError(M["invalid"])


def validate_record(entity: Entity, data: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    """partial=True validates only provided keys (PATCH); required checks apply on create."""
    fields = {f.key: f for f in live(entity.fields)}
    errors: dict[str, str] = {}
    cleaned: dict[str, Any] = {}
    for key, value in data.items():
        f = fields.get(key)
        if f is None:
            errors[key] = M["unknown_field"]
            continue
        if value is None or value == "":
            if f.required:
                errors[key] = M["required"]
            else:
                cleaned[key] = None
            continue
        try:
            cleaned[key] = _clean(f, value)
        except _BadValueError as bad:
            errors[key] = bad.message
    if not partial:
        for key, f in fields.items():
            if key in data or key in errors:
                continue
            if f.default is not None:
                cleaned[key] = f.default
            elif f.required:
                errors[key] = M["required"]
    if errors:
        raise AppError("VALIDATION_ERROR", status_code=422, extra={"fields": errors})
    return cleaned
