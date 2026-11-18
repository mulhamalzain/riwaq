"""Catalog, cashier, invoices, shifts and stock (PRD 8.3, 13.2, 13.5). RLS forced on all.
History tables are append-only for the app role (no UPDATE/DELETE grants).

Revision ID: 0003_pos
Revises: 0002_config_engine
"""

from alembic import op

revision = "0003_pos"
down_revision = "0002_config_engine"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
MUTABLE = ("categories", "products", "cash_sessions", "orders", "order_items", "invoice_counters")
APPEND_ONLY = ("stock_ledger", "cash_movements", "payments", "invoices", "refunds")


def _execute_script(sql: str) -> None:
    for statement in sql.split(";\n"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    op.execute("create extension if not exists pg_trgm")  # Arabic-friendly fuzzy search
    _execute_script(
        """
        create table categories (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 60),
          sort int not null default 0,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          deleted_at timestamptz,
          unique (tenant_id, id)
        );
        create index categories_tenant_idx on categories (tenant_id, sort);

        create table products (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          category_id uuid,
          name text not null check (length(name) between 1 and 120),
          kind text not null default 'item' check (kind in ('item', 'service', 'weighed')),
          price int not null check (price >= 0),
          tax_bp int not null default 1500 check (tax_bp between 0 and 10000),
          sku text check (length(sku) <= 60),
          barcode text check (length(barcode) <= 60),
          track_stock boolean not null default true,
          available boolean not null default true,
          is_sample boolean not null default false,
          sort int not null default 0,
          attrs jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz,
          unique (tenant_id, id),
          foreign key (tenant_id, category_id) references categories (tenant_id, id)
        );
        create index products_tenant_idx on products (tenant_id, category_id, sort);
        create unique index products_barcode_key on products (tenant_id, barcode)
          where barcode is not null and deleted_at is null;
        create index products_name_trgm on products using gin (name gin_trgm_ops);

        create table cash_sessions (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          status text not null default 'open' check (status in ('open', 'closed')),
          opening_float int not null check (opening_float >= 0),
          opened_by uuid not null,
          opened_at timestamptz not null default now(),
          closed_by uuid,
          closed_at timestamptz,
          expected_cash int,
          counted_cash int,
          variance int,
          denominations jsonb,
          note text check (length(note) <= 300),
          unique (tenant_id, id),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id)
        );
        create unique index cash_sessions_one_open on cash_sessions (tenant_id, branch_id)
          where status = 'open';

        create table cash_movements (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          session_id uuid not null,
          kind text not null check (kind in ('in', 'out')),
          amount int not null check (amount > 0),
          reason text not null check (length(reason) between 1 and 200),
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, session_id) references cash_sessions (tenant_id, id)
        );
        create index cash_movements_session_idx on cash_movements (tenant_id, session_id);

        create table orders (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          session_id uuid not null,
          order_type text not null default 'takeaway'
            check (order_type in ('dine_in', 'takeaway', 'delivery', 'drive_thru', 'booking')),
          status text not null default 'completed'
            check (status in ('completed', 'partially_refunded', 'refunded')),
          net int not null, vat int not null, gross int not null,
          idempotency_key text not null check (length(idempotency_key) between 8 and 80),
          training boolean not null default false,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          unique (tenant_id, idempotency_key),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id),
          foreign key (tenant_id, session_id) references cash_sessions (tenant_id, id)
        );
        create index orders_tenant_created_idx on orders (tenant_id, created_at desc);
        create index orders_session_idx on orders (tenant_id, session_id);

        create table order_items (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_id uuid not null,
          product_id uuid,
          name text not null,
          unit_price int not null, qty_milli int not null, tax_bp int not null,
          discount int not null default 0,
          net int not null, vat int not null, gross int not null,
          refunded_qty_milli int not null default 0 check (refunded_qty_milli >= 0),
          unique (tenant_id, id),
          foreign key (tenant_id, order_id) references orders (tenant_id, id),
          check (refunded_qty_milli <= qty_milli)
        );
        create index order_items_order_idx on order_items (tenant_id, order_id);

        create table payments (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_id uuid not null,
          method text not null check (method in ('cash', 'card', 'transfer')),
          amount int not null,
          tendered int,
          change int,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, order_id) references orders (tenant_id, id)
        );
        create index payments_order_idx on payments (tenant_id, order_id);

        create table invoice_counters (
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          next_seq bigint not null default 1,
          primary key (tenant_id, branch_id)
        );

        create table invoices (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          order_id uuid not null,
          kind text not null check (kind in ('simplified', 'credit_note')),
          seq bigint not null,
          number text not null,
          original_invoice_id uuid,
          issued_at timestamptz not null default now(),
          seller jsonb not null,
          lines jsonb not null,
          net int not null, vat int not null, gross int not null,
          reason text check (length(reason) <= 300),
          created_by uuid not null,
          unique (tenant_id, id),
          unique (tenant_id, branch_id, seq),
          foreign key (tenant_id, order_id) references orders (tenant_id, id),
          foreign key (tenant_id, original_invoice_id) references invoices (tenant_id, id),
          check ((kind = 'credit_note') = (original_invoice_id is not null))
        );
        create index invoices_tenant_issued_idx on invoices (tenant_id, issued_at desc);
        create index invoices_order_idx on invoices (tenant_id, order_id);

        create table refunds (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          order_id uuid not null,
          credit_note_id uuid not null,
          reason text not null check (length(reason) between 1 and 300),
          net int not null, vat int not null, gross int not null,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, order_id) references orders (tenant_id, id),
          foreign key (tenant_id, credit_note_id) references invoices (tenant_id, id)
        );
        create index refunds_order_idx on refunds (tenant_id, order_id);

        create table stock_ledger (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          product_id uuid not null,
          qty_milli int not null check (qty_milli <> 0),
          reason text not null check (reason in ('sale', 'refund', 'adjust', 'purchase')),
          ref_id uuid,
          created_by uuid,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, product_id) references products (tenant_id, id),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id)
        );
        create index stock_ledger_product_idx on stock_ledger (tenant_id, product_id, branch_id)
        """
    )
    for table in MUTABLE + APPEND_ONLY:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
    op.execute(f"grant select, insert, update on {', '.join(MUTABLE)} to {APP}")
    op.execute(f"grant select, insert on {', '.join(APPEND_ONLY)} to {APP}")


def downgrade() -> None:
    op.execute(
        "drop table if exists stock_ledger, refunds, invoices, invoice_counters, payments, "
        "order_items, orders, cash_movements, cash_sessions, products, categories cascade"
    )
