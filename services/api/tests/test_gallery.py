"""M7.7f (PRD 9.4): every ready-made screen in templates/gallery.json is a valid addition to
each business template (the designer adds it to the draft; the server validates on save)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app.config_engine.validate import validate_config

ROOT = Path(__file__).resolve().parents[3] / "templates"
GALLERY = json.loads((ROOT / "gallery.json").read_text(encoding="utf-8"))["items"]
BASES = ["_base.json", "cafe.json"]


def _add(config: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
    cfg = copy.deepcopy(config)
    entity = item["entity"]
    cfg["entities"].append(entity)
    for view in item["views"]:
        cfg["views"].append({**view, "entity": entity["key"]})
        if view["type"] != "form":
            cfg["navigation"].append({"view": view["key"], "icon": "list"})
    return cfg


def test_gallery_has_the_prd_examples() -> None:
    titles = [i["title"] for i in GALLERY]
    for t in ("مقاسات العميل", "طابور السيارات", "حجز كرسي", "طلبات التوصيل", "متابعة الصلاحية"):
        assert t in titles


@pytest.mark.parametrize("base", BASES)
@pytest.mark.parametrize("item", GALLERY, ids=[i["id"] for i in GALLERY])
def test_gallery_item_is_valid_on_each_template(base: str, item: dict[str, Any]) -> None:
    config = json.loads((ROOT / base).read_text(encoding="utf-8"))["config"]
    validate_config(_add(config, item))
