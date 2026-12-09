"""Loyalty points (M12.1, PRD 13.6): one program per shop (off until the owner turns it on: points
per riyal, what a point is worth in halalas, optional expiry in days) and an append-only points
book per customer. A sale may be paid partly with points («نقاط»). Additive only.

Revision ID: 0023_loyalty
Revises: 0022_batches
"""

from alembic import op

revision = "0023_loyalty"
down_revision = "0022_batches"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _rls(table: str) -> None:
    op.execute(f"alter table {table} enable row level security")
    op.execute(f"alter table {table} force row level security")
    op.execute(
        f"create policy tenant_isolation on {table} "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )


def upgrade() -> None:
    op.execute(
        """
        create table loyalty_programs (
          tenant_id uuid primary key references tenants(id) on delete cascade,
          enabled boolean not null default false,
          points_per_riyal int not null default 1 check (points_per_riyal between 1 and 1000),
          point_value int not null default 5 check (point_value between 1 and 10000),
          expiry_days int check (expiry_days is null or expiry_days between 1 and 3650),
          updated_by uuid,
          updated_at timestamptz not null default now()
        )
        """
    )
    _rls("loyalty_programs")
    op.execute(f"grant select, insert, update on loyalty_programs to {APP}")
    op.execute(
        """
        create table loyalty_ledger (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          customer_id uuid not null,
          kind text not null check (kind in ('earn', 'redeem', 'reverse', 'refund')),
          points int not null check (points <> 0),
          order_id uuid,
          expires_at timestamptz,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, customer_id) references customers (tenant_id, id),
          check ((kind in ('earn', 'refund')) = (points > 0))
        )
        """
    )
    op.execute(
        "create index loyalty_ledger_customer_idx on loyalty_ledger (tenant_id, customer_id, id)"
    )
    op.execute("create index loyalty_ledger_order_idx on loyalty_ledger (tenant_id, order_id)")
    _rls("loyalty_ledger")
    # Append-only, like the other books.
    op.execute(f"grant select, insert on loyalty_ledger to {APP}")
    op.execute("alter table payments drop constraint payments_method_check")
    op.execute(
        "alter table payments add constraint payments_method_check "
        "check (method in ('cash', 'card', 'transfer', 'credit', 'points'))"
    )


def downgrade() -> None:
    op.execute("drop table if exists loyalty_ledger")
    op.execute("drop table if exists loyalty_programs")
