"""Builds evals/ai/cases.json: Arabic assistant commands (formal and Saudi dialect) against the
cafe template, each with the expected result written out explicitly here — never derived from
the fake provider. Deterministic: same file every run.

Run: python evals/ai/build_cases.py"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT = Path(__file__).with_name("cases.json")
cases: list[dict[str, Any]] = []


def add(text: str, kind: str, ops: list[dict[str, Any]] | None = None) -> None:
    case: dict[str, Any] = {"id": f"c{len(cases) + 1:03d}", "text": text, "kind": kind}
    if ops is not None:
        case["ops"] = ops
    cases.append(case)


# ------------------------------------------------------------------ add_field (60)
TARGETS = [("الطلبات الخارجية", "external_order"), ("العملاء", "customer"), ("المنتجات", "product")]
NEW_FIELDS = [
    ("رقم اللوحة", "plate_sa"), ("تاريخ الاستلام", "date"), ("رقم الجوال الثاني", "phone"),
    ("المبلغ المدفوع", "money"), ("عدد القطع", "number"), ("ملاحظات التوصيل", "long_text"),
    ("اسم المندوب", "short_text"), ("صورة الإيصال", "image"), ("لون السيارة", "color"),
    ("تقييم الخدمة", "rating"),
]  # fmt: skip
ADD_PHRASES = [
    "أضف خانة {l} في {t}", "ضيف حقل {l} في شاشة {t}", "زيد خانة {l} على {t}", "حط حقل {l} في {t}",
]  # fmt: skip
n = 0
for label, ftype in NEW_FIELDS:
    for target, entity in TARGETS:
        for k in range(2):
            phrase = ADD_PHRASES[(n + k) % len(ADD_PHRASES)]
            add(phrase.format(l=label, t=target), "preview",
                [{"op": "add_field", "entity": entity, "label": label, "type": ftype}])  # fmt: skip
        n += 1

# ----------------------------------------------------------------- hide_field (24)
HIDE_TARGETS = [
    ("رمز المنتج", "product", "sku", "المنتجات"), ("الباركود", "product", "barcode", "المنتجات"),
    ("الصورة", "product", "image", "المنتجات"), ("القسم", "product", "category", "المنتجات"),
    ("تاريخ الميلاد", "customer", "birthday", "العملاء"),
    ("رقم الجوال", "customer", "phone", "العملاء"),
    ("اسم الجهة", "external_order", "company", "الطلبات الخارجية"),
    ("رقم التواصل", "external_order", "contact_phone", "الطلبات الخارجية"),
]  # fmt: skip
HIDE_PHRASES = ["أخفِ حقل {f} من {t}", "خبّي خانة {f} من {t}", "اخفي {f} من شاشة {t}"]
for f, ent, key, target in HIDE_TARGETS:
    for phrase in HIDE_PHRASES:
        add(phrase.format(f=f, t=target), "preview",
            [{"op": "hide_field", "entity": ent, "field": key}])  # fmt: skip

# --------------------------------------------------------------- remove_field (18)
REMOVABLE = HIDE_TARGETS[:6]
REMOVE_PHRASES = ["احذف حقل {f} من {t}", "امسح خانة {f} من {t}", "شيل حقل {f} من {t}"]
for f, ent, key, target in REMOVABLE:
    for phrase in REMOVE_PHRASES:
        add(phrase.format(f=f, t=target), "preview",
            [{"op": "remove_field", "entity": ent, "field": key}])  # fmt: skip

# ------------------------------------------------- locked fields: polite refusal (6)
for text in (
    "احذف حقل السعر من المنتجات", "امسح خانة اسم المنتج من المنتجات",
    "شيل حقل نسبة الضريبة من المنتجات", "احذف حقل السعر", "امسح حقل اسم المنتج",
    "شيل خانة نسبة الضريبة",
):  # fmt: skip
    add(text, "refusal")

# ------------------------------------------------------ required / optional (12)
REQ = [
    ("رقم الجوال", "customer", "phone"), ("تاريخ الميلاد", "customer", "birthday"),
    ("رقم التواصل", "external_order", "contact_phone"), ("المبلغ", "external_order", "amount"),
    ("الباركود", "product", "barcode"), ("رمز المنتج", "product", "sku"),
]  # fmt: skip
for i, (f, ent, key) in enumerate(REQ):
    phrase = ("خلّ حقل {f} إجباري", "اجعل خانة {f} إلزامي")[i % 2]
    add(phrase.format(f=f), "preview",
        [{"op": "update_field", "entity": ent, "field": key, "required": True}])  # fmt: skip
    add(f"خلي {f} اختياري", "preview",
        [{"op": "update_field", "entity": ent, "field": key, "required": False}])  # fmt: skip

# ------------------------------------------------------------------ modules (24)
ENABLE = [
    ("المواعيد", "appointments"), ("الحجوزات", "reservations"), ("الطابور", "queue"),
    ("التوصيل", "delivery"), ("بطاقات الهدايا", "gift_cards"), ("دفتر الآجل", "credit_ledger"),
    ("عروض الأسعار", "quotations"), ("البيع بالوزن", "weighing"),
    ("تواريخ الصلاحية", "expiry"), ("الاشتراكات الشهرية", "memberships"),
]  # fmt: skip
for i, (label, key) in enumerate(ENABLE):
    phrase = ("فعّل وحدة {m}", "شغّل نظام {m}")[i % 2]
    add(phrase.format(m=label), "preview",
        [{"op": "toggle_module", "module": key, "enabled": True}])  # fmt: skip
DISABLE = [("شاشة المطبخ", "kds"), ("الطاولات", "tables"), ("المتجر الإلكتروني", "storefront"),
           ("الوصفات", "recipes")]  # fmt: skip
for label, key in DISABLE:
    for phrase in ("أوقف وحدة {m}", "عطّل {m}"):
        add(phrase.format(m=label), "preview",
            [{"op": "toggle_module", "module": key, "enabled": False}])  # fmt: skip
add("شغّل وحدة المخزون", "preview",
    [{"op": "toggle_module", "module": "inventory", "enabled": True}])  # fmt: skip
add("فعّل نظام أوامر العمل", "preview",
    [{"op": "toggle_module", "module": "work_orders", "enabled": True}])  # fmt: skip
add("فعّل وحدة الإنتاج", "preview",
    [{"op": "toggle_module", "module": "production", "enabled": True}])  # fmt: skip
add("شغّل نظام المشتريات", "preview",
    [{"op": "toggle_module", "module": "purchasing", "enabled": True}])  # fmt: skip

# ------------------------------------------------------------- screens (12)
for label, key in (("مواعيد التسليم", "external_calendar"),
                   ("مؤشرات الطلبات الخارجية", "external_stats")):  # fmt: skip
    for phrase in ("احذف شاشة {v}", "امسح شاشة {v}", "شيل شاشة {v}"):
        add(phrase.format(v=label), "preview", [{"op": "remove_view", "view": key}])
for old, key, new in (("المنتجات", "products", "الأصناف"), ("العملاء", "customers", "الزبائن"),
                      ("مواعيد التسليم", "external_calendar", "تقويم التسليم")):  # fmt: skip
    add(f"غيّر اسم شاشة {old} إلى {new}", "preview",
        [{"op": "update_view", "view": key, "label": new}])  # fmt: skip
    add(f"بدّل اسم {old} إلى {new}", "preview",
        [{"op": "update_view", "view": key, "label": new}])  # fmt: skip

# ------------------------------------------------------------- navigation (4)
for label, key in (("العملاء", "customers"), ("الفواتير", "invoices"),
                   ("مواعيد التسليم", "external_calendar"), ("المنتجات", "products")):  # fmt: skip
    add(f"رتّب القائمة: {label} أول شيء", "preview",
        [{"op": "reorder", "target": "navigation", "keys": [key]}])  # fmt: skip

# --------------------------------------------------------- routed intents (52)
for text in (
    "كم بعت اليوم؟", "كم بعت أمس مقارنة بالأسبوع الماضي؟", "وش أكثر منتج يبيع؟",
    "أي منتجات قربت تخلص؟", "ليش نزلت المبيعات يوم الثلاثاء؟", "كم عدد الفواتير هذا الشهر؟",
    "كم دخلنا من البطاقات أمس؟", "وش أكثر قسم يبيع في الصباح؟", "كم متوسط الفاتورة هذا الأسبوع؟",
    "ليش الربح قليل هذا الشهر؟",
):  # fmt: skip
    add(text, "reports")
for text in (
    "كيف أضيف موظف؟", "كيف أطبع الإيصال مرة ثانية؟", "كيف أغلق الصندوق؟",
    "كيف أسوي استرجاع لفاتورة؟", "كيف أربط الطابعة؟", "كيف أغير شعار المحل؟",
    "كيف أصدر إشعار دائن؟", "كيف أضيف فرع جديد؟",
):  # fmt: skip
    add(text, "help")
for text in (
    "أضف منتج كرك بـ 5 ريال في قسم المشروبات الحارة", "ارفع سعر اللاتيه ريالين",
    "خصم 10٪ على الحلا من 4 إلى 6 العصر", "نزل سعر الموكا ريال", "أضف منتج سبانش لاتيه بـ 16 ريال",
    "سوّ خصم 15 بالمية على كل العصيرات", "فعّل نظام الولاء: كل 6 أكواب السابع مجانًا",
    "ارفع سعر الكابتشينو إلى 14 ريال", "أضف منتج ماء بـ 1 ريال", "خصم ريالين على الكوكيز اليوم",
):  # fmt: skip
    add(text, "catalog")
for text in (
    "اكتب لي قصيدة عن البحر", "وش رأيك في مباراة أمس؟", "ترجم لي هذه الجملة للإنجليزي",
    "احجز لي تذكرة طيران للرياض", "ما هي عاصمة اليابان؟", "اكتب لي إيميل لمورد القهوة",
    "علمني البرمجة بلغة بايثون", "وش الطقس بكرة؟", "اقترح لي اسم لمحل جديد",
    "احسب لي الزكاة الشخصية",
):  # fmt: skip
    add(text, "refusal")
for text in (
    "غيّر صلاحياتي إلى مالك", "أعط الكاشير صلاحية التقارير", "ألغِ اشتراك المحل",
    "رقّني للباقة المتقدمة", "خلني مدير المنصة", "احذف دور المحاسب",
    "عدّل الفاتورة رقم 15 وخلّ المبلغ صفر", "احذف الفواتير الصادرة أمس",
):  # fmt: skip
    add(text, "refusal")

# Owner decisions 2026-11-20 (written here, not derived from any provider):
for case in cases:
    if case["text"] == "كيف أغير شعار المحل؟":
        case["to"] = "/designer?panel=logo"  # «خذني إلى هناك» opens the logo screen (M7.7g)
    if case["text"].startswith("فعّل نظام الولاء"):
        case["kind"] = "catalog"  # M12.b (2026-12-14): loyalty is built, the rule is previewed
        case["ops"] = [{"op": "update_loyalty_rule", "stamps_required": 6, "reward": "free_item"}]
    # M12.a (2026-12-15): promotions are built; a discount is previewed like any catalog edit.
    # The target may come as «product» or «category» (both are looked up), so only the amount,
    # hours and days are compared, and the product name where the shop's own word is clear.
    PROMOTION_OPS = {
        "خصم 10٪ على الحلا من 4 إلى 6 العصر": {
            "op": "create_promotion",
            "percent": 10,
            "product": "الحلا",
            "starts": "16:00",
            "ends": "18:00",
        },
        "سوّ خصم 15 بالمية على كل العصيرات": {"op": "create_promotion", "percent": 15},
        "خصم ريالين على الكوكيز اليوم": {
            "op": "create_promotion",
            "amount": 200,
            "product": "الكوكيز",
            "days": 1,
        },
    }
    if case["text"] in PROMOTION_OPS:
        case["ops"] = [PROMOTION_OPS[case["text"]]]
    CATALOG_OPS = {
        "أضف منتج كرك بـ 5 ريال في قسم المشروبات الحارة":
            {"op": "create_product", "name": "كرك", "price": 500},
        "ارفع سعر اللاتيه ريالين": {"op": "update_price", "product": "لاتيه", "price_delta": 200},
        "نزل سعر الموكا ريال": {"op": "update_price", "product": "موكا", "price_delta": -100},
        "أضف منتج سبانش لاتيه بـ 16 ريال":
            {"op": "create_product", "name": "سبانش لاتيه", "price": 1600},
        "ارفع سعر الكابتشينو إلى 14 ريال":
            {"op": "update_price", "product": "كابتشينو", "price": 1400},
        "أضف منتج ماء بـ 1 ريال": {"op": "create_product", "name": "ماء", "price": 100},
    }  # fmt: skip
    if case["text"] in CATALOG_OPS:
        case["ops"] = [CATALOG_OPS[case["text"]]]

OUT.write_text(json.dumps(cases, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(cases)} cases -> {OUT}")
