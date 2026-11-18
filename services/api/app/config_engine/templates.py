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


def template_config(business_type: str) -> dict[str, Any]:
    name = business_type if (templates_dir() / f"{business_type}.json").exists() else "_base"
    config: dict[str, Any] = copy.deepcopy(_load(name)["config"])
    config["business_type"] = business_type
    return config


def template_catalog(business_type: str) -> dict[str, Any]:
    """Sample categories/products for the business type (empty for the base template)."""
    name = business_type if (templates_dir() / f"{business_type}.json").exists() else "_base"
    catalog: dict[str, Any] = copy.deepcopy(_load(name).get("catalog") or {})
    return catalog
