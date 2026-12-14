"""Automatic promotions (M12.a, PRD 13.2 «العروض التلقائية»): a percent or an amount per piece off
a product, a category or everything, with optional first/last day and optional daily hours. The
terms never change after creation (a sale made offline is judged by them later); the owner can
only stop and restart one, and the assistant's «تراجع» removes one nobody used. Each discounted
line is written in an append-only book. Additive only.

Revision ID: 0029_promotions
Revises: 0028_gift_card_void
"""

from alembic import op

revision = "0029_promotions"
down_revision = "0028_gift_card_void"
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
        create table promotions (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 80),
          kind text not null check (kind in ('percent', 'amount')),
          value int not null,
          product_id uuid,
          category_id uuid,
          starts_on date,
          ends_on date,
          start_time time,
          end_time time,
          active boolean not null default true,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          check (
            (kind = 'percent' and value between 1 and 100)
            or (kind = 'amount' and value between 100 and 100000000)
          ),
          check (product_id is null or category_id is null),
          check (starts_on is null or ends_on is null or starts_on <= ends_on),
          check ((start_time is null) = (end_time is null)),
          check (start_time is null or start_time <> end_time)
        )
        """
    )
    _rls("promotions")
    op.execute(f"grant select, insert, delete on promotions to {APP}")
    op.execute(f"grant update (active) on promotions to {APP}")
    op.execute(
        """
        create table promotion_uses (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          promotion_id uuid not null,
          order_id uuid not null,
          discount int not null check (discount >= 0),
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, promotion_id) references promotions (tenant_id, id)
        )
        """
    )
    op.execute("create index promotion_uses_promo_idx on promotion_uses (tenant_id, promotion_id)")
    _rls("promotion_uses")
    op.execute(f"grant select, insert on promotion_uses to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists promotion_uses")
    op.execute("drop table if exists promotions")
