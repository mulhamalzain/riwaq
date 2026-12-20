"""Schema-level constants shared by migrations, checks and tests."""

from typing import Final

APP_ROLE: Final = "riwaq_app"

# Platform tables have no tenant_id and are not under RLS (PRD 8.1 allows these when
# named explicitly). Access to them is mediated by the auth/platform services only.
PLATFORM_TABLES: Final[frozenset[str]] = frozenset(
    {
        "tenants",
        "users",
        "refresh_tokens",
        "otp_codes",
        "plans",
        "contact_leads",
        "platform_announcements",
        "platform_template_overrides",
    }
)

# Tenant tables whose rows may never be updated or deleted by the app.
APPEND_ONLY_TABLES: Final[frozenset[str]] = frozenset(
    {
        "audit_log",
        "ai_calls",
        "message_log",
        "credit_ledger",
        "subscription_events",
        "subscription_invoices",
        "device_jobs",
    }
)
