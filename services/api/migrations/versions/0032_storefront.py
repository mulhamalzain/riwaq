"""M13.1 «المنيو العام» (PRD 13.7, 13.18): unique public slug per shop on `tenants`, and
per-tenant `storefront_settings` under forced RLS. Additive only; one SQL statement per
`op.execute` for asyncpg.

Revision ID: 0032_storefront
Revises: 0031_morning_summaries
"""

from alembic import op

revision = "0032_storefront"
down_revision = "0031_morning_summaries"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("alter table tenants add column slug text")
    op.execute(
        "update tenants set slug = 's-' || substring(replace(id::text, '-', '') from 21 for 12) "
        "where slug is null"
    )
    op.execute(
        "alter table tenants add constraint tenants_slug_format "
        "check (slug is null or slug ~ '^[a-z0-9][a-z0-9-]{1,58}[a-z0-9]$')"
    )
    op.execute("create unique index tenants_slug_unique on tenants (slug) where slug is not null")

    op.execute(
        """
        create table storefront_settings (
          tenant_id uuid primary key references tenants(id) on delete cascade,
          enabled boolean not null default true,
          opens text check (opens is null or opens ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
          closes text check (closes is null or closes ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
          cutoff_minutes int not null default 0 check (cutoff_minutes between 0 and 180),
          eastern_digits boolean not null default false,
          welcome_note text not null default '' check (char_length(welcome_note) <= 200),
          updated_at timestamptz not null default now()
        )
        """
    )
    op.execute("alter table storefront_settings enable row level security")
    op.execute("alter table storefront_settings force row level security")
    op.execute(
        "create policy tenant_isolation on storefront_settings "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on storefront_settings to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists storefront_settings")
    op.execute("drop index if exists tenants_slug_unique")
    op.execute("alter table tenants drop constraint if exists tenants_slug_format")
    op.execute("alter table tenants drop column if exists slug")
