"""Suppliers and purchases (M11.6, PRD 13.5): purchase orders with their lines, receipts that may
come in parts, and payments to the supplier. Payments are append-only. Additive only.

Revision ID: 0018_purchases
Revises: 0017_production
"""

from alembic import op

revision = "0018_purchases"
down_revision = "0017_production"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("suppliers", "purchase_orders", "purchase_lines", "purchase_payments")


def upgrade() -> None:
    for statement in (
        """
        create table suppliers (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 120),
          phone text check (length(phone) <= 20),
          note text check (length(note) <= 300),
          created_at timestamptz not null default now(),
          deleted_at timestamptz,
          unique (tenant_id, id)
        )
        """,
        """
        create table purchase_orders (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          supplier_id uuid not null,
          number int not null check (number > 0),
          status text not null default 'open'
            check (status in ('open', 'partial', 'received', 'cancelled')),
          total int not null check (total >= 0),
          created_by uuid,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          unique (tenant_id, number),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id),
          foreign key (tenant_id, supplier_id) references suppliers (tenant_id, id)
        )
        """,
        """
        create table purchase_lines (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_id uuid not null,
          product_id uuid not null,
          qty_milli int not null check (qty_milli > 0),
          unit_cost int not null check (unit_cost >= 0),
          received_milli int not null default 0 check (received_milli >= 0),
          unique (order_id, product_id),
          check (received_milli <= qty_milli),
          foreign key (tenant_id, order_id) references purchase_orders (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id)
        )
        """,
        """
        create table purchase_payments (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_id uuid not null,
          amount int not null check (amount > 0),
          created_by uuid,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, order_id) references purchase_orders (tenant_id, id)
        )
        """,
        "create index purchase_lines_order_idx on purchase_lines (tenant_id, order_id)",
        "create index purchase_payments_order_idx on purchase_payments (tenant_id, order_id)",
    ):
        op.execute(statement)
    for table in TABLES:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
    for table in ("suppliers", "purchase_orders", "purchase_lines"):
        op.execute(f"grant select, insert, update on {table} to {APP}")
    op.execute(f"grant select, insert on purchase_payments to {APP}")  # money paid: append-only


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"drop table if exists {table}")
