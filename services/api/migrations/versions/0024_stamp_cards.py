"""Stamp cards (M12.2, PRD 13.6, path 19): a card on one product or one category with the stamps it
needs; an append-only stamp book per customer and card. A card is stopped, never deleted.
Additive only.

Revision ID: 0024_stamp_cards
Revises: 0023_loyalty
"""

from alembic import op

revision = "0024_stamp_cards"
down_revision = "0023_loyalty"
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
        create table stamp_cards (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (char_length(name) between 1 and 200),
          product_id uuid,
          category_id uuid,
          stamps_needed int not null check (stamps_needed between 2 and 50),
          active boolean not null default true,
          created_by uuid,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id),
          check ((product_id is null) <> (category_id is null))
        )
        """
    )
    _rls("stamp_cards")
    op.execute(f"grant select, insert, update on stamp_cards to {APP}")
    op.execute(
        """
        create table stamp_ledger (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          customer_id uuid not null,
          card_id uuid not null,
          stamps int not null check (stamps <> 0),
          order_id uuid,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, customer_id) references customers (tenant_id, id),
          foreign key (tenant_id, card_id) references stamp_cards (tenant_id, id)
        )
        """
    )
    op.execute(
        "create index stamp_ledger_customer_idx on stamp_ledger (tenant_id, customer_id, card_id)"
    )
    _rls("stamp_ledger")
    op.execute(f"grant select, insert on stamp_ledger to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists stamp_ledger")
    op.execute("drop table if exists stamp_cards")
