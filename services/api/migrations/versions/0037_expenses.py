"""M14.1 (PRD 13.9): expenses table with forced RLS, branch/category filters, VAT input tracking,
recurring monthly flag, media attachment, and soft delete. Additive only; one SQL statement per
`op.execute` for asyncpg.

Revision ID: 0037_expenses
Revises: 0036_delivery_prayer_ramadan
"""

from alembic import op

revision = "0037_expenses"
down_revision = "0036_delivery_prayer_ramadan"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table expenses (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid null references branches(id) on delete set null,
          category text not null check (
            category in (
              'rent',
              'salaries',
              'utilities',
              'materials',
              'maintenance',
              'marketing',
              'other'
            )
          ),
          title text not null check (char_length(title) between 1 and 160),
          amount_halalas int not null check (amount_halalas > 0),
          vat_halalas int not null default 0 check (
            vat_halalas >= 0 and vat_halalas <= amount_halalas
          ),
          expense_date date not null,
          recurring_monthly boolean not null default false,
          attachment_media_id uuid null,
          notes text not null default '' check (char_length(notes) <= 300),
          created_by uuid null references users(id) on delete set null,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          deleted_at timestamptz null
        )
        """
    )
    op.execute(
        "create index ix_expenses_tenant_date on expenses(tenant_id, expense_date desc) "
        "where deleted_at is null"
    )
    op.execute("alter table expenses enable row level security")
    op.execute("alter table expenses force row level security")
    op.execute(
        f"create policy tenant_isolation on expenses "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on expenses to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists expenses")
