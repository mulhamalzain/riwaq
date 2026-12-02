"""Board actions (M9.2, PRD 18.2 path 2): «سيارتك جاهزة» once per item, and paying for a board
item at the cashier. Additive only.

Revision ID: 0007_board_actions
Revises: 0006_customers
"""

from alembic import op

revision = "0007_board_actions"
down_revision = "0006_customers"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    # One row per message attempt. Only the last four digits of the phone are kept.
    op.execute(
        """
        create table message_log (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          record_id uuid not null,
          event text not null check (event in ('ready')),
          status text not null check (status in ('sent', 'failed')),
          phone_last4 text not null check (phone_last4 ~ '^[0-9]{4}$'),
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index message_log_record_idx on message_log (tenant_id, record_id)")
    op.execute("alter table message_log enable row level security")
    op.execute("alter table message_log force row level security")
    op.execute(
        "create policy tenant_isolation on message_log "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on message_log to {APP}")  # history: append only

    op.execute("alter table orders add column record_id uuid")
    op.execute(
        "create index orders_record_idx on orders (tenant_id, record_id) "
        "where record_id is not null"
    )


def downgrade() -> None:
    op.execute("drop index if exists orders_record_idx")
    op.execute("alter table orders drop column if exists record_id")
    op.execute("drop table if exists message_log")
