"""M8.1: assistant operations — allowlist parsing, applying to a draft, guard, and the
fixed-template Arabic preview (PRD 10.2, 10.4)."""

from __future__ import annotations

from typing import Any

import pytest

from app.ai.ops import (
    AssistantRefusalError,
    OpsInvalidError,
    apply_ops,
    parse_ops,
    preview_lines,
)
from app.config_engine.templates import template_config
from app.config_engine.validate import ConfigInvalidError, check_change, validate_config


def cafe() -> dict[str, Any]:
    return template_config("cafe")


def run(ops: list[dict[str, Any]]) -> dict[str, Any]:
    return apply_ops(cafe(), parse_ops(ops))


def entity(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    return next(e for e in cfg["entities"] if e["key"] == key)


def field(cfg: dict[str, Any], ent: str, key: str) -> dict[str, Any]:
    return next(f for f in entity(cfg, ent)["fields"] if f["key"] == key)


def view(cfg: dict[str, Any], key: str) -> dict[str, Any]:
    return next(v for v in cfg["views"] if v["key"] == key)


# ------------------------------------------------------------------ allowlist parsing


def test_unknown_operation_is_rejected() -> None:
    for bad in ("delete_tenant", "update_role", "set_subscription", "patch", "sql"):
        with pytest.raises(OpsInvalidError):
            parse_ops([{"op": bad}])


def test_extra_keys_are_rejected() -> None:
    with pytest.raises(OpsInvalidError):
        parse_ops([{"op": "hide_field", "entity": "product", "field": "sku", "locked": False}])


def test_operation_count_is_bounded() -> None:
    with pytest.raises(OpsInvalidError):
        parse_ops([{"op": "hide_field", "entity": "product", "field": "sku"}] * 21)


def test_all_whitelisted_names_parse() -> None:
    ops = parse_ops(
        [
            {
                "op": "add_field",
                "entity": "external_order",
                "label": "رقم اللوحة",
                "type": "plate_sa",
            },
            {"op": "update_field", "entity": "customer", "field": "phone", "required": True},
            {"op": "hide_field", "entity": "product", "field": "sku"},
            {"op": "remove_field", "entity": "customer", "field": "birthday"},
            {"op": "reorder", "target": "navigation", "keys": ["customers", "products"]},
            {"op": "add_view", "label": "الطلبات", "type": "list", "entity": "external_order"},
            {"op": "update_view", "view": "products", "label": "الأصناف"},
            {"op": "remove_view", "view": "external_calendar"},
            {
                "op": "add_entity",
                "label": "سيارة",
                "fields": [{"label": "رقم اللوحة", "type": "plate_sa"}],
            },
            {"op": "toggle_module", "module": "appointments", "enabled": True},
            {"op": "update_label", "key": "product", "label": "صنف"},
            {"op": "update_nav", "view": "invoices", "hidden": True},
            {"op": "create_product", "name": "كرك", "price": 500, "category": "hot"},
            {"op": "update_price", "product": "لاتيه", "price_delta": 200},
            {"op": "create_promotion", "label": "خصم الحلا", "percent": 10},
            {"op": "update_loyalty_rule", "stamps_required": 6, "reward": "free_item"},
        ]
    )
    assert len(ops) == 16


# ------------------------------------------------------------------------ applying


def test_add_field_lands_in_entity_and_every_form() -> None:
    cfg = run(
        [
            {
                "op": "add_field",
                "entity": "external_order",
                "label": "رقم اللوحة",
                "type": "plate_sa",
                "required": True,
            }
        ]
    )
    added = entity(cfg, "external_order")["fields"][-1]
    assert added["label"] == "رقم اللوحة" and added["type"] == "plate_sa"
    assert added["required"] is True
    assert added["key"].startswith("f_")
    assert added["key"] in view(cfg, "external_form")["sections"][-1]["fields"]
    validate_config(cfg)


def test_select_field_needs_options_and_gets_ascii_values() -> None:
    cfg = run(
        [
            {
                "op": "add_field",
                "entity": "customer",
                "label": "المدينة",
                "type": "select",
                "options": ["الرياض", "جدة"],
            }
        ]
    )
    options = entity(cfg, "customer")["fields"][-1]["options"]
    assert [o["label"] for o in options] == ["الرياض", "جدة"]
    assert all(o["value"].isascii() for o in options)
    validate_config(cfg)


def test_update_hide_and_soft_remove() -> None:
    cfg = run(
        [
            {
                "op": "update_field",
                "entity": "customer",
                "field": "phone",
                "required": True,
                "label": "الجوال",
            },
            {"op": "hide_field", "entity": "product", "field": "sku"},
            {"op": "remove_field", "entity": "customer", "field": "birthday"},
        ]
    )
    assert field(cfg, "customer", "phone")["required"] is True
    assert field(cfg, "customer", "phone")["label"] == "الجوال"
    assert field(cfg, "product", "sku")["hidden"] is True
    assert field(cfg, "customer", "birthday")["deleted_at"]  # recycle bin, not hard delete
    validate_config(cfg)


def test_remove_view_also_leaves_navigation() -> None:
    cfg = run([{"op": "remove_view", "view": "external_calendar"}])
    assert view(cfg, "external_calendar")["deleted_at"]
    assert "external_calendar" not in [n["view"] for n in cfg["navigation"]]
    validate_config(cfg)


def test_reorder_navigation_keeps_unlisted_items_after() -> None:
    cfg = run([{"op": "reorder", "target": "navigation", "keys": ["customers", "products"]}])
    order = [n["view"] for n in cfg["navigation"]]
    assert order[:2] == ["customers", "products"]
    assert sorted(order) == sorted(n["view"] for n in cafe()["navigation"])


def test_reorder_fields_inside_a_view() -> None:
    cfg = run(
        [
            {
                "op": "reorder",
                "target": "fields",
                "view": "external_form",
                "keys": ["notes", "company"],
            }
        ]
    )
    main = view(cfg, "external_form")["sections"]
    flat = [k for s in main for k in s["fields"]]
    assert set(flat) == {k for s in view(cafe(), "external_form")["sections"] for k in s["fields"]}
    for bad in ({"view": "external_form", "keys": ["nope"]}, {"keys": ["notes"]}):
        with pytest.raises(OpsInvalidError):
            run([{"op": "reorder", "target": "fields", **bad}])


def test_add_entity_is_records_with_list_and_form_and_nav() -> None:
    cfg = run(
        [
            {
                "op": "add_entity",
                "label": "سيارة",
                "label_plural": "السيارات",
                "fields": [{"label": "رقم اللوحة", "type": "plate_sa"}],
            }
        ]
    )
    new = cfg["entities"][-1]
    assert new["storage"] == "records" and new["key"].startswith("e_")
    kinds = {v["type"] for v in cfg["views"] if v["entity"] == new["key"]}
    assert kinds == {"list", "form"}
    validate_config(cfg)


def test_toggle_module_and_labels_and_nav() -> None:
    cfg = run(
        [
            {"op": "toggle_module", "module": "appointments", "enabled": True},
            {"op": "toggle_module", "module": "kds", "enabled": False},
            {"op": "update_label", "key": "product", "label": "صنف"},
            {"op": "update_nav", "view": "invoices", "hidden": True},
        ]
    )
    assert "appointments" in cfg["modules"] and "kds" not in cfg["modules"]
    assert cfg["labels"]["product"] == "صنف"
    assert next(n for n in cfg["navigation"] if n["view"] == "invoices")["hidden"] is True
    validate_config(cfg)


def test_unknown_targets_are_invalid_not_ignored() -> None:
    for op in (
        {"op": "hide_field", "entity": "product", "field": "nope"},
        {"op": "update_view", "view": "nope", "label": "س"},
        {"op": "add_field", "entity": "nope", "label": "س", "type": "number"},
    ):
        with pytest.raises(OpsInvalidError):
            run([op])


def test_input_config_is_not_mutated() -> None:
    original = cafe()
    snapshot = repr(original)
    apply_ops(original, parse_ops([{"op": "hide_field", "entity": "product", "field": "sku"}]))
    assert repr(original) == snapshot


# --------------------------------------------------------------------------- guard


def test_locked_field_cannot_be_removed_but_can_be_hidden() -> None:
    with pytest.raises(AssistantRefusalError) as exc:
        run([{"op": "remove_field", "entity": "invoice", "field": "vat_number"}])
    assert exc.value.message == (
        "لا أستطيع حذف حقل الرقم الضريبي لأنه مطلوب في فواتير هيئة الزكاة. "
        "أستطيع إخفاءه من شاشة الكاشير فقط، هل تريد ذلك؟"
    )
    run([{"op": "hide_field", "entity": "invoice", "field": "vat_number"}])


def test_locked_field_type_or_lock_cannot_change() -> None:
    with pytest.raises(OpsInvalidError):  # type/locked are not editable attributes at all
        parse_ops([{"op": "update_field", "entity": "product", "field": "price", "type": "number"}])


def test_invoice_entity_is_read_only_for_the_assistant() -> None:
    """Invoices are official documents: no new fields, no renames (PRD 10.3)."""
    for op in (
        {"op": "add_field", "entity": "invoice", "label": "ملاحظة", "type": "short_text"},
        {"op": "update_field", "entity": "invoice", "field": "total", "label": "المجموع"},
    ):
        with pytest.raises(AssistantRefusalError) as exc:
            run([op])
        assert exc.value.message == (
            "لا أستطيع تعديل الفواتير الصادرة. تستطيع إصدار إشعار دائن من صفحة الفاتورة."
        )


def test_result_still_passes_the_change_guard() -> None:
    before = validate_config(cafe())
    after = validate_config(
        run([{"op": "add_field", "entity": "product", "label": "السعرات", "type": "number"}])
    )
    check_change(before, after, has_data=lambda e, f: True)


def test_semantic_breakage_is_reported_by_the_validator() -> None:
    cfg = run([{"op": "remove_field", "entity": "external_order", "field": "stage"}])
    with pytest.raises(ConfigInvalidError):  # kanban needs its stage field
        validate_config(cfg)


# ------------------------------------------------------------------------- preview


def test_preview_is_fixed_arabic_template_text() -> None:
    base = cafe()
    ops = parse_ops(
        [
            {
                "op": "add_field",
                "entity": "external_order",
                "label": "رقم اللوحة",
                "type": "plate_sa",
            },
            {"op": "hide_field", "entity": "product", "field": "sku"},
            {"op": "remove_view", "view": "external_calendar"},
            {"op": "toggle_module", "module": "appointments", "enabled": True},
        ]
    )
    assert preview_lines(base, ops) == [
        "إضافة حقل «رقم اللوحة» من نوع «رقم لوحة سيارة» إلى «طلب خارجي».",
        "إخفاء الحقل «sku» من «منتج».".replace("sku", field(base, "product", "sku")["label"]),
        "حذف الشاشة «مواعيد التسليم». تبقى في سلة المحذوفات 30 يومًا.",
        "تفعيل وحدة «المواعيد».",
    ]


def test_preview_never_contains_latin_letters() -> None:
    ops = parse_ops(
        [
            {
                "op": "add_entity",
                "label": "سيارة",
                "fields": [{"label": "رقم اللوحة", "type": "plate_sa"}],
            },
            {"op": "reorder", "target": "navigation", "keys": ["customers"]},
            {"op": "update_label", "key": "product", "label": "صنف"},
            {"op": "update_nav", "view": "invoices", "hidden": True},
            {"op": "update_field", "entity": "customer", "field": "phone", "required": True},
        ]
    )
    for line in preview_lines(cafe(), ops):
        assert not any("a" <= ch.lower() <= "z" for ch in line), line
