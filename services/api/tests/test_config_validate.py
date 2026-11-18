"""Semantic validation of tenant configs (PRD 9.1, 9.2, 9.5)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from app.config_engine.validate import ConfigInvalidError, check_change, validate_config


def base() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "business_type": "car_wash",
        "modules": ["pos", "work_orders"],
        "entities": [
            {
                "key": "invoice",
                "label": "فاتورة",
                "storage": "core",
                "fields": [
                    {
                        "key": "vat_number",
                        "label": "الرقم الضريبي",
                        "type": "short_text",
                        "locked": True,
                    },
                    {"key": "total", "label": "الإجمالي", "type": "money", "locked": True},
                ],
            },
            {
                "key": "car",
                "label": "سيارة",
                "storage": "records",
                "title_field": "plate",
                "fields": [
                    {"key": "plate", "label": "رقم اللوحة", "type": "plate_sa", "required": True},
                    {
                        "key": "stage",
                        "label": "المرحلة",
                        "type": "select",
                        "options": [
                            {"value": "waiting", "label": "في الانتظار"},
                            {"value": "washing", "label": "قيد الغسيل"},
                        ],
                    },
                    {"key": "due", "label": "موعد التسليم", "type": "datetime"},
                    {"key": "price", "label": "السعر", "type": "money"},
                    {"key": "notes", "label": "ملاحظات", "type": "long_text"},
                ],
            },
        ],
        "views": [
            {
                "key": "cars",
                "label": "السيارات",
                "type": "list",
                "entity": "car",
                "columns": ["plate", "stage"],
            },
            {
                "key": "queue",
                "label": "طابور السيارات",
                "type": "kanban",
                "entity": "car",
                "stage_field": "stage",
            },
            {
                "key": "schedule",
                "label": "المواعيد",
                "type": "calendar",
                "entity": "car",
                "date_field": "due",
            },
            {
                "key": "stats",
                "label": "مؤشرات",
                "type": "metrics",
                "entity": "car",
                "metrics": [
                    {"key": "income", "label": "الدخل", "aggregate": "sum", "field": "price"}
                ],
            },
        ],
        "navigation": [{"view": "cars", "icon": "car"}, {"view": "queue", "icon": "kanban"}],
    }


def problems(cfg: dict[str, Any]) -> list[str]:
    with pytest.raises(ConfigInvalidError) as exc:
        validate_config(cfg)
    return [p.code for p in exc.value.problems]


def test_valid_config_passes() -> None:
    cfg = validate_config(base())
    assert [e.key for e in cfg.entities] == ["invoice", "car"]


def test_schema_errors_are_reported() -> None:
    cfg = base()
    cfg["entities"][1]["fields"][0]["type"] = "spaceship"
    assert problems(cfg) == ["SCHEMA"]


def test_duplicate_keys() -> None:
    cfg = base()
    cfg["entities"][1]["fields"].append({"key": "plate", "label": "مكرر", "type": "short_text"})
    assert "DUPLICATE_FIELD" in problems(cfg)


def test_view_must_reference_existing_entity_and_fields() -> None:
    cfg = base()
    cfg["views"][0]["columns"].append("ghost")
    cfg["views"].append({"key": "orphan", "label": "يتيمة", "type": "list", "entity": "nothing"})
    assert set(problems(cfg)) >= {"UNKNOWN_FIELD", "UNKNOWN_ENTITY"}


def test_kanban_needs_select_stage_field() -> None:
    cfg = base()
    cfg["views"][1]["stage_field"] = "notes"
    assert "BAD_STAGE_FIELD" in problems(cfg)


def test_calendar_needs_date_field() -> None:
    cfg = base()
    cfg["views"][2]["date_field"] = "plate"
    assert "BAD_DATE_FIELD" in problems(cfg)


def test_metric_sum_needs_numeric_field() -> None:
    cfg = base()
    cfg["views"][3]["metrics"][0]["field"] = "notes"
    assert "BAD_METRIC_FIELD" in problems(cfg)


def test_select_needs_unique_options() -> None:
    cfg = base()
    cfg["entities"][1]["fields"][1]["options"] = []
    assert "SELECT_WITHOUT_OPTIONS" in problems(cfg)


def test_navigation_must_point_to_existing_views() -> None:
    cfg = base()
    cfg["navigation"].append({"view": "missing", "icon": "x"})
    assert "UNKNOWN_VIEW" in problems(cfg)


def test_deleted_field_cannot_be_used_by_a_view() -> None:
    cfg = base()
    cfg["entities"][1]["fields"][1]["deleted_at"] = "2026-11-18T10:00:00Z"
    assert "UNKNOWN_FIELD" in problems(cfg) or "BAD_STAGE_FIELD" in problems(cfg)


def test_size_limit() -> None:
    cfg = base()
    cfg["entities"][1]["fields"][4]["help"] = "س" * 200
    big = copy.deepcopy(cfg)
    for i in range(40):
        big["entities"].append(
            {
                "key": f"e{i}",
                "label": "كيان",
                "storage": "records",
                "fields": [
                    {"key": f"f{j}", "label": "حقل", "type": "long_text", "help": "ح" * 200}
                    for j in range(150)
                ],
            }
        )
    assert "TOO_LARGE" in problems(big)


def test_every_problem_has_arabic_message() -> None:
    cfg = base()
    cfg["navigation"].append({"view": "missing", "icon": "x"})
    with pytest.raises(ConfigInvalidError) as exc:
        validate_config(cfg)
    assert all(
        p.message and not any("a" <= ch <= "z" for ch in p.message.lower())
        for p in exc.value.problems
    )


# ------------------------------------------------------------------ change guard (9.2)


def test_locked_field_cannot_be_removed() -> None:
    old = validate_config(base())
    new_raw = base()
    new_raw["entities"][0]["fields"] = new_raw["entities"][0]["fields"][1:]
    with pytest.raises(ConfigInvalidError) as exc:
        check_change(old, validate_config(new_raw), has_data=lambda e, f: False)
    assert exc.value.problems[0].code == "LOCKED_FIELD"
    assert exc.value.problems[0].message == (
        "هذا الحقل مطلوب نظاميًا ولا يمكن حذفه. تستطيع إخفاءه من هذه الشاشة فقط."
    )


def test_locked_field_can_be_renamed_and_hidden() -> None:
    old = validate_config(base())
    new_raw = base()
    new_raw["entities"][0]["fields"][0]["label"] = "رقم ضريبة القيمة المضافة"
    new_raw["entities"][0]["fields"][0]["hidden"] = True
    check_change(old, validate_config(new_raw), has_data=lambda e, f: True)


def test_locked_field_cannot_be_unlocked_or_soft_deleted() -> None:
    old = validate_config(base())
    for mutate in ("unlock", "delete"):
        new_raw = base()
        field = new_raw["entities"][0]["fields"][0]
        if mutate == "unlock":
            field["locked"] = False
        else:
            field["deleted_at"] = "2026-11-18T10:00:00Z"
        with pytest.raises(ConfigInvalidError):
            check_change(old, validate_config(new_raw), has_data=lambda e, f: False)


def test_entity_storage_cannot_change() -> None:
    """M7.8: flipping a core entity to records (or back) would let the records API write
    invoices/products outside their real tables."""
    old = validate_config(base())
    for idx, storage in ((0, "records"), (1, "core")):
        new_raw = base()
        new_raw["entities"][idx]["storage"] = storage
        with pytest.raises(ConfigInvalidError) as exc:
            check_change(old, validate_config(new_raw), has_data=lambda e, f: False)
        assert exc.value.problems[0].code == "STORAGE_CHANGE"


def test_core_entity_cannot_be_removed_or_invented() -> None:
    old = validate_config(base())
    removed = base()
    removed["entities"][0]["deleted_at"] = "2026-11-18T10:00:00Z"
    with pytest.raises(ConfigInvalidError) as exc:
        check_change(old, validate_config(removed), has_data=lambda e, f: False)
    assert "CORE_ENTITY" in {p.code for p in exc.value.problems}
    invented = base()
    invented["entities"].append({"key": "ledger", "label": "دفتر", "storage": "core", "fields": []})
    with pytest.raises(ConfigInvalidError) as exc:
        check_change(old, validate_config(invented), has_data=lambda e, f: False)
    assert exc.value.problems[0].code == "CORE_ENTITY"


def test_unsafe_type_change_blocked_only_when_data_exists() -> None:
    old = validate_config(base())
    new_raw = base()
    new_raw["entities"][1]["fields"][4]["type"] = "number"  # long_text -> number: unsafe
    new = validate_config(new_raw)
    with pytest.raises(ConfigInvalidError) as exc:
        check_change(old, new, has_data=lambda e, f: True)
    assert exc.value.problems[0].code == "UNSAFE_TYPE_CHANGE"
    check_change(old, new, has_data=lambda e, f: False)


def test_safe_type_change_allowed_with_data() -> None:
    old_raw = base()
    old_raw["entities"][1]["fields"][4]["type"] = "short_text"
    new_raw = base()  # short_text -> long_text
    check_change(validate_config(old_raw), validate_config(new_raw), has_data=lambda e, f: True)


def test_templates_found_from_shallow_container_layout(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.config_engine.templates import find_templates

    # Container layout: /srv/templates next to /srv/app/config_engine (only 3 levels deep).
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "_base.json").write_text("{}", encoding="utf-8")
    module_dir = tmp_path / "app" / "config_engine"
    module_dir.mkdir(parents=True)
    assert find_templates(module_dir) == tmp_path / "templates"
