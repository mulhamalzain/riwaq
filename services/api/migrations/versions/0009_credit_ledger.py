"""Credit book (M9.5c, PRD 13.9): sales «آجل» for a customer, payments and refunds against what
they owe. The ledger is append-only; a customer's balance is the sum of its rows. Additive only:
the payment method check is widened to accept «credit».

Revision ID: 0009_credit_ledger
Revises: 0008_appointments
"""

from alembic import op

revision = "0009_credit_ledger"
down_revision = "0008_appointments"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("alter table payments drop constraint payments_method_check")
    op.execute(
        "alter table payments add constraint payments_method_check "
        "check (method in ('cash', 'card', 'transfer', 'credit'))"
    )
    op.execute("alter table orders add column customer_id uuid")
    op.execute(
        "alter table orders add constraint orders_customer_fk foreign key (tenant_id, customer_id) "
        "references customers (tenant_id, id)"
    )
    op.execute(
        "create index orders_customer_idx on orders (tenant_id, customer_id) "
        "where customer_id is not null"
    )
    op.execute(
        """
        create table credit_ledger (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          customer_id uuid not null,
          kind text not null check (kind in ('sale', 'payment', 'refund')),
          amount int not null check (amount > 0),
          order_id uuid,
          method text check (method in ('cash', 'card', 'transfer')),
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, customer_id) references customers (tenant_id, id),
          check ((kind = 'payment') = (method is not null))
        )
        """
    )
    op.execute(
        "create index credit_ledger_customer_idx on credit_ledger (tenant_id, customer_id, id)"
    )
    op.execute("alter table credit_ledger enable row level security")
    op.execute("alter table credit_ledger force row level security")
    op.execute(
        "create policy tenant_isolation on credit_ledger "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on credit_ledger to {APP}")  # history: append only


def downgrade() -> None:
    op.execute("drop table if exists credit_ledger")
    op.execute("drop index if exists orders_customer_idx")
    op.execute("alter table orders drop constraint if exists orders_customer_fk")
    op.execute("alter table orders drop column if exists customer_id")
