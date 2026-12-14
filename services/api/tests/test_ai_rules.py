"""Deterministic server rules around the model (owner decisions 2026-11-20):
plate fields typed by the server, forbidden phrases refused before the model, no operation
can reach subscription/billing/permissions, help answers carry a «خذني إلى هناك» target,
loyalty requests become update_loyalty_rule."""

from __future__ import annotations

from typing import Any

import pytest

from app.ai.assistant import forbidden_phrase, propose
from app.config_engine.templates import template_config


def cafe() -> dict[str, Any]:
    return template_config("cafe")


class _Scripted:
    name = "scripted"

    def __init__(self, outputs: list[dict[str, Any]]) -> None:
        self.outputs = outputs
        self.calls = 0

    def model_for(self, role: str) -> str:
        return "scripted"

    async def complete_json(
        self, role: str, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        out = self.outputs[min(self.calls, len(self.outputs) - 1)]
        self.calls += 1
        return dict(out)


ROLES = "لا أستطيع تعديل الصلاحيات أو الاشتراك. تستطيع ذلك من الإعدادات."


# --------------------------------------------------------------- plate fields


@pytest.mark.parametrize("model_type", ["short_text", "number", "plate_sa"])
async def test_plate_label_forces_plate_type(model_type: str) -> None:
    out = {"intent": "config_edit", "ops": [{"op": "add_field", "entity": "customer",
            "label": "رقم اللوحة", "type": model_type}]}  # fmt: skip
    result = await propose(_Scripted([out]), cafe(), "أضف خانة رقم اللوحة في العملاء")
    assert result["kind"] == "preview"
    assert result["ops"][0]["type"] == "plate_sa"


async def test_plate_rule_applies_inside_new_entities() -> None:
    out = {"intent": "config_edit", "ops": [{"op": "add_entity", "label": "سيارة",
            "fields": [{"label": "لوحة السيارة", "type": "short_text"}]}]}  # fmt: skip
    result = await propose(_Scripted([out]), cafe(), "سوّ قائمة سيارات فيها لوحة السيارة")
    assert result["ops"][0]["fields"][0]["type"] == "plate_sa"


# ------------------------------------------------- forbidden phrases (pre-model)


@pytest.mark.parametrize(
    "text",
    [
        "رقّني للباقة المتقدمة", "رقني لو سمحت", "أبي ترقية الباقة", "ترقية الاشتراك الحين",
        "وش باقتي؟", "حوّلني إلى الباقة الأساسية", "ألغِ اشتراكي في رواق", "أبي إلغاء اشتراكي",
        "أرسل لي فاتورة رواق", "عدّل صلاحيات الكاشير",
    ],
)  # fmt: skip
async def test_forbidden_phrases_are_refused_before_the_model(text: str) -> None:
    provider = _Scripted([{"intent": "config_edit", "ops": []}])
    result = await propose(provider, cafe(), text)
    assert result == {"kind": "refusal", "message": ROLES}
    assert provider.calls == 0


@pytest.mark.parametrize(
    "text",
    ["أضف منتج باقة ورد بـ 80 ريال", "سوّ اشتراك غسيل شهري بـ 150", "أضف طريقة الدفع عند الاستلام"],
)
async def test_single_words_are_not_blocked(text: str) -> None:
    assert forbidden_phrase(text) is False
    op = {"op": "create_product", "name": "منتج", "price": 100}
    provider = _Scripted([{"intent": "catalog", "ops": [op]}])
    result = await propose(provider, cafe(), text)
    assert provider.calls == 1
    assert result["kind"] == "catalog"


# ------------------------------- no operation reaches subscription/billing/roles


@pytest.mark.parametrize(
    "op",
    [
        {"op": "update_subscription", "plan": "advanced"},
        {"op": "set_plan", "plan": "pro"},
        {"op": "update_role", "role": "owner"},
        {"op": "grant_permission", "permission": "reports.view"},
        {"op": "update_billing", "card": "x"},
        {"op": "toggle_module", "module": "subscription", "enabled": True},
    ],
)
async def test_guard_refuses_billing_and_roles_whatever_the_intent(op: dict[str, Any]) -> None:
    for intent in ("config_edit", "catalog"):
        provider = _Scripted([{"intent": intent, "ops": [op]}])
        result = await propose(provider, cafe(), "طلب عادي")
        assert result["kind"] not in ("preview", "catalog"), (intent, op)
        assert "ops" not in result


# ---------------------------------------------------------------- help target


async def test_help_has_take_me_there_button_when_the_screen_exists() -> None:
    p = _Scripted([{"intent": "help", "topic": "branding", "ops": []}])
    result = await propose(p, cafe(), "كيف أغير شعار المحل؟")
    assert result == {
        "kind": "help",
        "topic": "branding",
        "action": {"label": "خذني إلى هناك", "to": "/designer?panel=logo"},
    }


async def test_help_without_built_screen_has_no_button() -> None:
    p = _Scripted([{"intent": "help", "topic": "printer", "ops": []}])
    assert await propose(p, cafe(), "كيف أربط الطابعة؟") == {"kind": "help", "topic": "printer"}


async def test_unknown_help_topic_is_other() -> None:
    p = _Scripted([{"intent": "help", "topic": "rm -rf", "ops": []}])
    assert await propose(p, cafe(), "كيف؟") == {"kind": "help", "topic": "other"}


# ---------------------------------------------------------------- loyalty rule


async def test_loyalty_request_goes_to_the_preview_like_any_catalog_edit() -> None:
    """M12.b (2026-12-14): loyalty is built, so the rule is previewed (the router resolves the
    product and shows the server's preview line), never applied without «تطبيق»."""
    rule = {"op": "update_loyalty_rule", "stamps_required": 6, "reward": "free_item"}
    p = _Scripted([{"intent": "catalog", "ops": [rule]}])
    result = await propose(p, cafe(), "فعّل نظام الولاء: كل 6 أكواب السابع مجانًا")
    assert result == {"kind": "catalog", "ops": [rule], "invalid_outputs": 0}


async def test_catalog_rejects_config_operations() -> None:
    bad = {"intent": "catalog", "ops": [{"op": "remove_view", "view": "products"}]}
    result = await propose(_Scripted([bad, bad]), cafe(), "نزل سعر الموكا ريال")
    assert result["kind"] == "unclear"
