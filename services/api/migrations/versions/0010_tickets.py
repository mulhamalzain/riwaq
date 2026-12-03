"""Tables and open tickets (M10.1, PRD 13.8): a dine-in order sits on a table while items are
added in rounds; the kitchen reads the items; payment later turns it into a sale. Additive only.

Revision ID: 0010_tickets
Revises: 0009_credit_ledger
"""

from alembic import op

revision = "0010_tickets"
down_revision = "0009_credit_ledger"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("table_sections", "dining_tables", "tickets", "ticket_items")


def upgrade() -> None:
    # One statement per call: the driver refuses several commands in one prepared statement.
    for statement in (
        """
        create table table_sections (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 60),
          sort int not null default 0,
          unique (tenant_id, id)
        )
        """,
        """
        create table dining_tables (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          section_id uuid,
          name text not null check (length(name) between 1 and 60),
          seats int not null default 4 check (seats between 1 and 50),
          sort int not null default 0,
          deleted_at timestamptz,
          unique (tenant_id, id),
          foreign key (tenant_id, section_id) references table_sections (tenant_id, id)
        )
        """,
        """
        create table tickets (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          table_id uuid,
          number int not null check (number > 0),
          status text not null default 'open' check (status in ('open', 'paid', 'void')),
          bill_requested_at timestamptz,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (tenant_id, id),
          foreign key (tenant_id, table_id) references dining_tables (tenant_id, id)
        )
        """,
        """
        create unique index tickets_one_open_per_table on tickets (tenant_id, table_id)
          where status = 'open' and table_id is not null
        """,
        """
        create index tickets_open_idx on tickets (tenant_id, branch_id) where status = 'open'
        """,
        """
        create table ticket_items (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          ticket_id uuid not null,
          product_id uuid not null,
          name text not null,
          unit_price int not null check (unit_price >= 0),
          qty_milli int not null check (qty_milli > 0),
          tax_bp int not null,
          note text check (length(note) <= 200),
          round int not null check (round > 0),
          kitchen_status text not null default 'new'
            check (kitchen_status in ('new', 'preparing', 'ready', 'served')),
          created_at timestamptz not null default now(),
          foreign key (tenant_id, ticket_id) references tickets (tenant_id, id)
        )
        """,
        """
        create index ticket_items_ticket_idx on ticket_items (tenant_id, ticket_id)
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
        # Nothing is deleted: tables are soft-deleted, tickets are voided, items keep their history.
        op.execute(f"grant select, insert, update on {table} to {APP}")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"drop table if exists {table}")
