"""Fixed permission list and default roles (PRD 8.4). Owners build custom roles from this
list only. Labels are Arabic because they are shown in the roles screen."""

from typing import Final

PERMISSIONS: Final[dict[str, str]] = {
    "pos.sell": "البيع من الكاشير",
    "pos.discount": "تطبيق الخصومات",
    # M12.12 (owner 2026-12-16): owner and manager have it; the default cashier does not.
    "pos.offline_promotions": "عروض الساعات في البيع بلا اتصال",
    "pos.refund": "الاسترجاع",
    "pos.void": "إلغاء الطلبات",
    "pos.open_drawer": "فتح الدرج بدون بيع",
    "orders.manage": "إدارة الطلبات",
    "kds.view": "شاشة المطبخ",
    "catalog.edit": "تعديل المنتجات والأسعار",
    "inventory.view": "عرض المخزون",
    "inventory.edit": "تعديل المخزون",
    "inventory.approve": "اعتماد الجرد",
    "customers.view": "عرض العملاء",
    "customers.edit": "تعديل العملاء",
    "records.view": "عرض السجلات المخصصة",
    "records.edit": "تعديل السجلات المخصصة",
    "reports.view": "عرض التقارير",
    "reports.financial": "التقارير المالية",
    "invoices.issue": "إصدار الفواتير والإشعارات",
    "expenses.view": "عرض المصروفات",
    "expenses.manage": "إدارة المصروفات",
    "settings.edit": "تعديل الإعدادات",
    "builder.edit": "تعديل التصميم",
    "builder.publish": "نشر التصميم",
    "ai.use": "استخدام المساعد",
    "staff.manage": "إدارة الموظفين",
    "branches.manage": "إدارة الفروع",
    "roles.manage": "إدارة الأدوار والصلاحيات",
    "audit.view": "سجل النشاط",
    "billing.manage": "الاشتراك والفوترة",
}

_ALL = frozenset(PERMISSIONS)

DEFAULT_ROLES: Final[dict[str, tuple[str, frozenset[str]]]] = {
    "owner": ("المالك", _ALL),
    "manager": (
        "المدير",
        _ALL - {"billing.manage", "roles.manage", "builder.publish"},
    ),
    "cashier": (
        "الكاشير",
        frozenset(
            {
                "pos.sell",
                "pos.discount",
                "orders.manage",
                "customers.view",
                "customers.edit",
                "inventory.view",
                "records.view",
                "records.edit",
            }
        ),
    ),
    "kitchen": ("المطبخ", frozenset({"kds.view", "orders.manage", "records.view"})),
    "accountant": (
        "المحاسب",
        frozenset(
            {
                "reports.view",
                "reports.financial",
                "invoices.issue",
                "expenses.view",
                "expenses.manage",
                "audit.view",
                "customers.view",
                "inventory.view",
                "records.view",
            }
        ),
    ),
}


def unknown_permissions(perms: list[str]) -> list[str]:
    return [p for p in perms if p not in PERMISSIONS]
