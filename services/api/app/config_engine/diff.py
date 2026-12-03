"""«ما الذي تغيّر»: plain Arabic change list between two configs (PRD 9.4, 10.2.4).
Generated from fixed templates, never from a model."""

from __future__ import annotations

from app.config_engine.models import TenantConfig
from app.config_engine.validate import live

MODULE_NAMES: dict[str, str] = {
    "pos": "الكاشير",
    "catalog": "المنتجات",
    "inventory": "المخزون",
    "recipes": "الوصفات",
    "kds": "شاشة المطبخ",
    "tables": "الطاولات",
    "reservations": "الحجوزات",
    "appointments": "المواعيد",
    "work_orders": "أوامر العمل",
    "queue": "الطابور",
    "loyalty": "الولاء",
    "gift_cards": "بطاقات الهدايا",
    "storefront": "المنيو والمتجر",
    "delivery": "التوصيل",
    "weighing": "البيع بالوزن",
    "expiry": "الصلاحية والدفعات",
    "serials": "الأرقام التسلسلية",
    "rentals": "التأجير",
    "memberships": "الاشتراكات",
    "quotations": "عروض الأسعار",
    "credit_ledger": "دفتر الآجل",
    "purchasing": "المشتريات",
    "production": "الإنتاج",
}


def describe_changes(old: TenantConfig, new: TenantConfig) -> list[str]:
    out: list[str] = []
    old_entities = {e.key: e for e in live(old.entities)}
    new_entities = {e.key: e for e in live(new.entities)}

    # Plain words for owners (no «كيان»): the data is named the way they see it in the menu.
    for key, entity in new_entities.items():
        if key not in old_entities:
            out.append(f"إضافة نوع بيانات: {entity.label_plural or entity.label}")
    for key, entity in old_entities.items():
        if key not in new_entities:
            out.append(
                f"إزالة نوع بيانات: {entity.label_plural or entity.label} (البيانات المحفوظة تبقى)"
            )

    for key, new_entity in new_entities.items():
        old_entity = old_entities.get(key)
        if old_entity is None:
            continue
        old_fields = {f.key: f for f in live(old_entity.fields)}
        new_fields = {f.key: f for f in live(new_entity.fields)}
        for fk, f in new_fields.items():
            prev = old_fields.get(fk)
            if prev is None:
                out.append(f"إضافة حقل «{f.label}» إلى «{new_entity.label}»")
                continue
            if prev.label != f.label:
                out.append(f"إعادة تسمية «{prev.label}» إلى «{f.label}»")
            if bool(prev.hidden) != bool(f.hidden):
                verb = "إخفاء" if f.hidden else "إظهار"
                out.append(f"{verb} حقل «{f.label}»")
            if bool(prev.required) != bool(f.required):
                state = "إجباريًا" if f.required else "اختياريًا"
                out.append(f"جعل حقل «{f.label}» {state}")
            if prev.type != f.type:
                out.append(f"تغيير نوع حقل «{f.label}»")
        for fk, f in old_fields.items():
            if fk not in new_fields:
                out.append(f"حذف حقل «{f.label}» من «{new_entity.label}»")
        if [f.key for f in live(old_entity.fields)] != [
            f.key for f in live(new_entity.fields)
        ] and (set(old_fields) == set(new_fields)):
            out.append(f"إعادة ترتيب حقول «{new_entity.label}»")

    old_views = {v.key: v for v in live(old.views)}
    new_views = {v.key: v for v in live(new.views)}
    for key, view in new_views.items():
        prev_view = old_views.get(key)
        if prev_view is None:
            out.append(f"إضافة شاشة «{view.label}»")
        elif prev_view.label != view.label:
            out.append(f"إعادة تسمية شاشة «{prev_view.label}» إلى «{view.label}»")
        elif bool(prev_view.hidden) != bool(view.hidden):
            out.append(f"{'إخفاء' if view.hidden else 'إظهار'} شاشة «{view.label}»")
    for key, view in old_views.items():
        if key not in new_views:
            out.append(f"حذف شاشة «{view.label}»")

    if [n.view for n in old.navigation] != [n.view for n in new.navigation]:
        out.append("تعديل القائمة الجانبية")
    for module in sorted(set(new.modules) - set(old.modules)):
        out.append(f"تفعيل وحدة «{MODULE_NAMES[module]}»")
    for module in sorted(set(old.modules) - set(new.modules)):
        out.append(f"إيقاف وحدة «{MODULE_NAMES[module]}»")
    if old.pos != new.pos:
        out.append("تعديل إعدادات الكاشير")
    if old.receipt != new.receipt:
        out.append("تعديل شكل الإيصال")
    if old.storefront != new.storefront:
        out.append("تعديل ألوان المنيو وترتيبه")
    if old.home != new.home:
        out.append("تعديل مؤشرات الرئيسية")
    return out
