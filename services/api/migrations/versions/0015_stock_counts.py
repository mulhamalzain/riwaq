"""Stock count (M11.3, PRD 13.5 «الجرد»): a count holds, per product, what the system expected
when it started, what staff found, and the cost then. Approving it writes the differences to the
stock ledger (reason 'count'). Counts are never deleted; an open one can be cancelled.

Revision ID: 0015_stock_counts
Revises: 0014_waste
"""

from alembic import op

revision = "0015_stock_counts"
down_revision = "0014_waste"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("stock_counts", "stock_count_lines")


def upgrade() -> None:
    for statement in (
        """
        create table stock_counts (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          number int not null check (number > 0),
          full_count boolean not null,
          status text not null default 'open'
            check (status in ('open', 'submitted', 'approved', 'cancelled')),
          created_by uuid,
          created_at timestamptz not null default now(),
          submitted_at timestamptz,
          approved_by uuid,
          approved_at timestamptz,
          unique (tenant_id, id),
          unique (tenant_id, number),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id)
        )
        """,
        """
        create table stock_count_lines (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          count_id uuid not null,
          product_id uuid not null,
          expected_milli int not null,
          counted_milli int check (counted_milli is null or counted_milli >= 0),
          unit_cost int check (unit_cost is null or unit_cost >= 0),
          unique (count_id, product_id),
          foreign key (tenant_id, count_id) references stock_counts (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id)
        )
        """,
        """
        create index stock_count_lines_count_idx on stock_count_lines (tenant_id, count_id)
        """,
    ):
        op.execute(statement)
    for table in TABLES:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
        op.execute(f"grant select, insert, update on {table} to {APP}")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"drop table if exists {table}")
