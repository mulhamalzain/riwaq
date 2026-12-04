"""Transfers between branches (M11.7, PRD 13.5 «طلب ← إرسال ← استلام»). Sending writes the goods
out of the source branch; receiving writes what arrived into the destination; a shortage stays
on the line. Additive only.

Revision ID: 0019_transfers
Revises: 0018_purchases
"""

from alembic import op

revision = "0019_transfers"
down_revision = "0018_purchases"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("transfers", "transfer_lines")


def upgrade() -> None:
    for statement in (
        """
        create table transfers (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          number int not null check (number > 0),
          from_branch_id uuid not null,
          to_branch_id uuid not null,
          status text not null default 'requested'
            check (status in ('requested', 'sent', 'received', 'cancelled')),
          created_by uuid,
          created_at timestamptz not null default now(),
          sent_at timestamptz,
          received_at timestamptz,
          unique (tenant_id, id),
          unique (tenant_id, number),
          check (from_branch_id <> to_branch_id),
          foreign key (tenant_id, from_branch_id) references branches (tenant_id, id),
          foreign key (tenant_id, to_branch_id) references branches (tenant_id, id)
        )
        """,
        """
        create table transfer_lines (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          transfer_id uuid not null,
          product_id uuid not null,
          qty_milli int not null check (qty_milli > 0),
          received_milli int check (received_milli is null or received_milli >= 0),
          unique (transfer_id, product_id),
          check (received_milli is null or received_milli <= qty_milli),
          foreign key (tenant_id, transfer_id) references transfers (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id)
        )
        """,
        "create index transfer_lines_transfer_idx on transfer_lines (tenant_id, transfer_id)",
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
