"""Customers (UX-1.1): the customers screen becomes usable. Additive only.

Revision ID: 0006_customers
Revises: 0005_ai_quota
"""

from alembic import op

revision = "0006_customers"
down_revision = "0005_ai_quota"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table customers (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 120),
          phone text check (length(phone) <= 20),
          birthday date,
          notes text check (length(notes) <= 2000),
          attrs jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz,
          unique (tenant_id, id)
        )
        """
    )
    op.execute("create index customers_tenant_idx on customers (tenant_id, id desc)")
    op.execute("alter table customers enable row level security")
    op.execute("alter table customers force row level security")
    op.execute(
        "create policy tenant_isolation on customers "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on customers to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists customers")
