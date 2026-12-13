"""Discount codes (M12.4, PRD 13.6): a code unique in the shop, percent or amount off, optional
minimum order, number of uses and last moment; the owner can stop and restart it (the only
column that changes). Each use is written in an append-only book with the discount it gave.
Additive only.

Revision ID: 0026_coupons
Revises: 0025_gift_cards
"""

from alembic import op

revision = "0026_coupons"
down_revision = "0025_gift_cards"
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
        create table coupons (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          code text not null check (code ~ '^[A-Z0-9]{3,20}$'),
          kind text not null check (kind in ('percent', 'amount')),
          value int not null,
          min_order int not null default 0 check (min_order between 0 and 100000000),
          max_uses int check (max_uses is null or max_uses between 1 and 100000),
          expires_at timestamptz,
          active boolean not null default true,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          unique (tenant_id, code),
          unique (tenant_id, id),
          check (
            (kind = 'percent' and value between 1 and 100)
            or (kind = 'amount' and value between 100 and 100000000)
          )
        )
        """
    )
    _rls("coupons")
    op.execute(f"grant select, insert on coupons to {APP}")
    op.execute(f"grant update (active) on coupons to {APP}")
    op.execute(
        """
        create table coupon_uses (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          coupon_id uuid not null,
          order_id uuid not null,
          discount int not null check (discount >= 0),
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, coupon_id) references coupons (tenant_id, id)
        )
        """
    )
    op.execute("create index coupon_uses_coupon_idx on coupon_uses (tenant_id, coupon_id)")
    _rls("coupon_uses")
    op.execute(f"grant select, insert on coupon_uses to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists coupon_uses")
    op.execute("drop table if exists coupons")
