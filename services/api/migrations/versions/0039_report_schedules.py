"""M14.6 (PRD 13.10): `report_schedules` under forced RLS. Additive only; one SQL statement
per `op.execute` for asyncpg.

Revision ID: 0039_report_schedules
Revises: 0038_quotes
"""

from alembic import op

revision = "0039_report_schedules"
down_revision = "0038_quotes"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table report_schedules (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          dataset text not null check (dataset in ('sales', 'vat', 'expenses', 'pnl')),
          format text not null check (format in ('csv', 'pdf')),
          cadence text not null check (cadence in ('daily', 'weekly', 'monthly')),
          recipient_email text not null default '' check (char_length(recipient_email) <= 160),
          active boolean not null default true,
          last_run_at timestamptz null,
          created_by uuid null references users(id) on delete set null,
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        "create index ix_report_schedules_tenant on report_schedules(tenant_id, created_at desc)"
    )
    op.execute("alter table report_schedules enable row level security")
    op.execute("alter table report_schedules force row level security")
    op.execute(
        f"create policy tenant_isolation on report_schedules "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on report_schedules to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists report_schedules")
