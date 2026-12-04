"""Production orders (M11.5, PRD 13.5): a product whose recipe is made ahead in batches
(«يُحضَّر دفعات») has its ingredients taken out when a batch is produced, and is then sold from
its own stock. Each batch is recorded with its cost. Additive only.

Revision ID: 0017_production
Revises: 0016_recipes
"""

from alembic import op

revision = "0017_production"
down_revision = "0016_recipes"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("alter table products add column made_in_batches boolean not null default false")
    op.execute(
        """
        create table production_orders (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          number int not null check (number > 0),
          product_id uuid not null,
          qty_milli int not null check (qty_milli > 0),
          cost int,
          created_by uuid,
          created_at timestamptz not null default now(),
          unique (tenant_id, number),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id)
        )
        """
    )
    op.execute("alter table production_orders enable row level security")
    op.execute("alter table production_orders force row level security")
    op.execute(
        "create policy tenant_isolation on production_orders "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    # A batch is a stock record: insert and read only.
    op.execute(f"grant select, insert on production_orders to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists production_orders")
    op.execute("alter table products drop column if exists made_in_batches")
