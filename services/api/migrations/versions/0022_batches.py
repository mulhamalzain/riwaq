"""Batches with expiry (M11.9, PRD 13.5): a receipt with an expiry date opens a batch; ledger rows
may point at the batch they moved, so each batch's remaining quantity is computed like the
balance. Sales take the batch that expires first. Additive only.

Revision ID: 0022_batches
Revises: 0021_cancel_reasons
"""

from alembic import op

revision = "0022_batches"
down_revision = "0021_cancel_reasons"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table stock_batches (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          product_id uuid not null,
          expires_on date not null,
          lot text check (lot is null or char_length(lot) <= 40),
          created_by uuid,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id),
          foreign key (tenant_id, product_id) references products (tenant_id, id)
        )
        """
    )
    op.execute(
        "create index stock_batches_product_idx on stock_batches "
        "(tenant_id, product_id, branch_id, expires_on)"
    )
    op.execute("alter table stock_batches enable row level security")
    op.execute("alter table stock_batches force row level security")
    op.execute(
        "create policy tenant_isolation on stock_batches "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on stock_batches to {APP}")
    op.execute("alter table stock_ledger add column batch_id uuid")
    op.execute("create index stock_ledger_batch_idx on stock_ledger (tenant_id, batch_id)")


def downgrade() -> None:
    op.execute("alter table stock_ledger drop column if exists batch_id")
    op.execute("drop table if exists stock_batches")
