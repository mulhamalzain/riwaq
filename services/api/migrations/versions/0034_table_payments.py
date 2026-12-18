"""M13.4 «الدفع على الطاولة» (PRD 13.7): append-only `table_payments` ledger under forced RLS.
Additive only; one SQL statement per `op.execute` for asyncpg.

Revision ID: 0034_table_payments
Revises: 0033_online_orders
"""

from alembic import op

revision = "0034_table_payments"
down_revision = "0033_online_orders"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table table_payments (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          ticket_id uuid not null references tickets(id),
          table_id uuid not null references dining_tables(id),
          mode text not null check (mode in ('all', 'items', 'equal')),
          amount_halalas int not null check (amount_halalas > 0),
          tip_halalas int not null default 0 check (tip_halalas >= 0),
          total_paid_halalas int not null check (total_paid_halalas > 0),
          provider text not null,
          provider_ref text not null,
          receipt_number text not null,
          idempotency_key text not null check (char_length(idempotency_key) between 1 and 120),
          created_at timestamptz not null default now(),
          unique (tenant_id, idempotency_key)
        )
        """
    )
    op.execute("alter table table_payments enable row level security")
    op.execute("alter table table_payments force row level security")
    op.execute(
        "create policy tenant_isolation on table_payments "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on table_payments to {APP}")
    op.execute("create index table_payments_ticket_idx on table_payments (tenant_id, ticket_id)")


def downgrade() -> None:
    op.execute("drop index if exists table_payments_ticket_idx")
    op.execute("drop table if exists table_payments")
