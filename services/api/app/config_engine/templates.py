"""Business templates (PRD 11). templates/<business_type>.json, or templates/_base.json
until that type's own template exists (M9)."""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any


def find_templates(start: Path) -> Path:
    """Walk up from start to the first folder containing templates/_base.json. Works for
    the repo (services/api/app/...) and the container (/srv/app/...) alike."""
    for folder in (start, *start.parents):
        candidate = folder / "templates"
        if (candidate / "_base.json").exists():
            return candidate
    raise RuntimeError("templates directory not found")


def templates_dir() -> Path:
    return find_templates(Path(__file__).resolve().parent)


@lru_cache(maxsize=64)
def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((templates_dir() / f"{name}.json").read_text("utf-8"))
    return data


@lru_cache(maxsize=1)
def business_types() -> dict[str, str]:
    """Business type key -> Arabic name (templates/business_types.json)."""
    return {t["key"]: t["name"] for g in _load("business_types")["groups"] for t in g["types"]}


def profile(business_type: str) -> dict[str, Any]:
    """What this business type sees: wording, starter items, screens, examples (UX-1)."""
    types: dict[str, Any] = _load("profiles")["types"]
    return dict(types.get(business_type) or types["other"])


def is_service(business_type: str) -> bool:
    return bool(profile(business_type)["kind"] == "service")


def _own_template(business_type: str) -> str:
    """The type's own full template if it has one (M9 adds more), else the base."""
    known = business_type in business_types()
    has_file = (templates_dir() / f"{business_type}.json").exists()
    return business_type if known and has_file else "_base"


# Wording of the product entity for businesses that sell services (barber, tailor, gym ...).
_SERVICE_WORDS = {
    "منتج": "خدمة",
    "المنتجات": "الخدمات",
    "اسم المنتج": "اسم الخدمة",
    "رمز المنتج": "رمز الخدمة",
}


def service_words(config: dict[str, Any]) -> dict[str, Any]:
    """Replace the default product wording with service wording. Labels the owner already
    changed are left alone (only exact defaults match)."""
    for entity in config["entities"]:
        if entity["key"] != "product":
            continue
        for part in (entity, *entity["fields"]):
            for attr in ("label", "label_plural"):
                if part.get(attr) in _SERVICE_WORDS:
                    part[attr] = _SERVICE_WORDS[part[attr]]
    for view in config["views"]:
        if view["entity"] == "product" and view["label"] in _SERVICE_WORDS:
            view["label"] = _SERVICE_WORDS[view["label"]]
    return config


_VIEW_ICONS = {"kanban": "kanban", "calendar": "calendar"}


def _add_screens(config: dict[str, Any], ids: list[str]) -> None:
    """Build the shop from ready-made parts (PRD 11.1): the same items as the designer's gallery,
    so what a new shop starts with and what it can add later never drift apart."""
    items = {i["id"]: i for i in _load("gallery")["items"]}
    for screen in ids:
        item = copy.deepcopy(items[screen])
        entity = item["entity"]
        config["entities"].append(entity)
        for view in item["views"]:
            config["views"].append({**view, "entity": entity["key"]})
            if view["type"] != "form":
                icon = _VIEW_ICONS.get(view["type"], "list")
                config["navigation"].append({"view": view["key"], "icon": icon})


def template_config(business_type: str) -> dict[str, Any]:
    config: dict[str, Any] = copy.deepcopy(_load(_own_template(business_type))["config"])
    config["business_type"] = business_type
    if _own_template(business_type) == "_base":
        _add_screens(config, profile(business_type)["screens"])
    methods = profile(business_type).get("payment_methods")
    if methods:  # M9.5c: e.g. a grocery sells «آجل» to regular customers
        config.setdefault("pos", {})["payment_methods"] = list(methods)
    return service_words(config) if is_service(business_type) else config


# M9.6 (PRD 11.3): what «نشاط آخر» can ask for. Built parts only: the online menu, loyalty,
# quotations and generic staged orders are not offered until they exist.
NEEDS: tuple[str, ...] = (
    "pos", "inventory", "appointments", "delivery", "subscriptions", "credit", "weighing", "expiry",
)  # fmt: skip
_NEED_SCREENS = {
    "appointments": "bookings",
    "delivery": "deliveries",
    "subscriptions": "memberships",
    "expiry": "expiry",
}
_NEED_MODULES = {"pos": "pos", "inventory": "inventory"}
_WITH_CREDIT = ["cash", "card", "transfer", "credit"]


def _need_screens(needs: list[str]) -> list[str]:
    return [_NEED_SCREENS[n] for n in NEEDS if n in needs and n in _NEED_SCREENS]


def needs_config(needs: list[str]) -> dict[str, Any]:
    """«نشاط آخر» built by fixed rules from the owner's choices (no model, no new logic)."""
    config = template_config("other")
    _add_screens(config, _need_screens(needs))
    wanted = {_NEED_MODULES[n] for n in needs if n in _NEED_MODULES}
    config["modules"] = [
        m for m in config["modules"] if m not in _NEED_MODULES.values() or m in wanted
    ]
    if "credit" in needs:
        config.setdefault("pos", {})["payment_methods"] = list(_WITH_CREDIT)
    return config


def needs_preview(needs: list[str]) -> dict[str, Any]:
    """What the owner reviews before starting (PRD 11.3 step 4)."""
    items = {i["id"]: i for i in _load("gallery")["items"]}
    config = needs_config(needs)
    pos = config.get("pos") or {}
    return {
        "screens": [
            {"id": s, "title": items[s]["title"], "summary": items[s]["summary"]}
            for s in _need_screens(needs)
        ],
        "modules": config["modules"],
        "payment_methods": pos.get("payment_methods") or _WITH_CREDIT[:3],
    }


def template_catalog(business_type: str) -> dict[str, Any]:
    """Starter categories and items for the business type (the owner can remove them)."""
    own: dict[str, Any] = copy.deepcopy(_load(_own_template(business_type)).get("catalog") or {})
    catalog: dict[str, Any] = (
        own if own.get("products") else copy.deepcopy(profile(business_type)["catalog"])
    )
    return catalog
