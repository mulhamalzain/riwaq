"""M13.3 «الطلب أونلاين» (PRD 13.7, 13.3, 18.2 path 18): `online_orders` and
`online_order_items` under forced RLS. Additive only; one SQL statement per `op.execute`
for asyncpg.

Revision ID: 0033_online_orders
Revises: 0032_storefront
"""

from alembic import op

revision = "0033_online_orders"
down_revision = "0032_storefront"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table online_orders (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_number int not null,
          fulfillment text not null check (fulfillment in ('pickup', 'table')),
          table_id uuid references dining_tables(id),
          table_name text,
          customer_name text not null check (char_length(customer_name) between 1 and 120),
          customer_phone text not null check (char_length(customer_phone) between 9 and 20),
          note text not null default '' check (char_length(note) <= 240),
          status text not null default 'new' check (
            status in ('new', 'accepted', 'preparing', 'ready', 'completed', 'rejected')
          ),
          prep_minutes int check (prep_minutes is null or prep_minutes between 1 and 180),
          reject_reason text not null default '' check (char_length(reject_reason) <= 200),
          net int not null check (net >= 0),
          vat int not null check (vat >= 0),
          gross int not null check (gross >= 0),
          idempotency_key text not null check (char_length(idempotency_key) between 1 and 120),
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (tenant_id, order_number),
          unique (tenant_id, idempotency_key)
        )
        """
    )
    op.execute("alter table online_orders enable row level security")
    op.execute("alter table online_orders force row level security")
    op.execute(
        "create policy tenant_isolation on online_orders "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on online_orders to {APP}")

    op.execute(
        """
        create table online_order_items (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          online_order_id uuid not null references online_orders(id) on delete cascade,
          product_id uuid not null references products(id),
          product_name text not null,
          qty int not null check (qty between 1 and 99),
          unit_price int not null check (unit_price >= 0),
          tax_bp int not null check (tax_bp >= 0),
          discount int not null default 0 check (discount >= 0),
          net int not null check (net >= 0),
          vat int not null check (vat >= 0),
          gross int not null check (gross >= 0),
          note text not null default '' check (char_length(note) <= 120)
        )
        """
    )
    op.execute("alter table online_order_items enable row level security")
    op.execute("alter table online_order_items force row level security")
    op.execute(
        "create policy tenant_isolation on online_order_items "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on online_order_items to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists online_order_items")
    op.execute("drop table if exists online_orders")
