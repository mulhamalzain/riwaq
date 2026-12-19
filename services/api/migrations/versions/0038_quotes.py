"""M14.5 (PRD 13.9 «عروض الأسعار»): quotes & quote_items under forced RLS, plus SECURITY DEFINER
token resolver for public /q/{token} without bypassing RLS. Additive only; one SQL statement per
`op.execute` for asyncpg.

Revision ID: 0038_quotes
Revises: 0037_expenses
"""

from alembic import op

revision = "0038_quotes"
down_revision = "0037_expenses"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table quotes (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid null references branches(id) on delete set null,
          quote_number text not null check (char_length(quote_number) between 1 and 40),
          public_token text not null unique check (char_length(public_token) between 12 and 80),
          customer_id uuid null,
          customer_name text not null check (char_length(customer_name) between 1 and 120),
          customer_phone text not null default '' check (char_length(customer_phone) <= 20),
          status text not null default 'draft' check (
            status in ('draft', 'sent', 'accepted', 'rejected', 'expired', 'converted')
          ),
          valid_until date not null,
          subtotal_halalas int not null default 0 check (subtotal_halalas >= 0),
          vat_halalas int not null default 0 check (vat_halalas >= 0),
          gross_halalas int not null default 0 check (gross_halalas >= 0),
          notes text not null default '' check (char_length(notes) <= 300),
          converted_order_id uuid null,
          created_by uuid null references users(id) on delete set null,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (tenant_id, quote_number)
        )
        """
    )
    op.execute("create index ix_quotes_tenant_created on quotes(tenant_id, created_at desc)")
    op.execute("alter table quotes enable row level security")
    op.execute("alter table quotes force row level security")
    op.execute(
        f"create policy tenant_isolation on quotes "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on quotes to {APP}")

    op.execute(
        """
        create table quote_items (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          quote_id uuid not null references quotes(id) on delete cascade,
          product_id uuid null,
          name text not null check (char_length(name) between 1 and 160),
          qty_milli int not null check (qty_milli > 0),
          unit_price_halalas int not null check (unit_price_halalas >= 0),
          tax_bp int not null default 1500 check (tax_bp between 0 and 10000),
          net_halalas int not null check (net_halalas >= 0),
          vat_halalas int not null check (vat_halalas >= 0),
          gross_halalas int not null check (gross_halalas >= 0)
        )
        """
    )
    op.execute("create index ix_quote_items_quote on quote_items(tenant_id, quote_id)")
    op.execute("alter table quote_items enable row level security")
    op.execute("alter table quote_items force row level security")
    op.execute(
        f"create policy tenant_isolation on quote_items "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on quote_items to {APP}")

    op.execute(
        """
        create or replace function resolve_quote_by_token(p_token text)
        returns table (tenant_id uuid, quote_id uuid, shop_name text)
        language sql
        security definer
        set search_path = public
        as $$
          select q.tenant_id, q.id, t.name
          from quotes q
          join tenants t on t.id = q.tenant_id
          where q.public_token = p_token
          limit 1
        $$
        """
    )
    op.execute("revoke all on function resolve_quote_by_token(text) from public")
    op.execute(f"grant execute on function resolve_quote_by_token(text) to {APP}")


def downgrade() -> None:
    op.execute("drop function if exists resolve_quote_by_token(text)")
    op.execute("drop table if exists quote_items")
    op.execute("drop table if exists quotes")
