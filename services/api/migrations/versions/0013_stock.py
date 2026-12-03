"""Stock screen (M11.1, PRD 13.5): each product may have its own low-stock level, and a manual
adjustment keeps the reason the owner wrote. Additive only (the ledger stays append-only).

Revision ID: 0013_stock
Revises: 0012_table_plan
"""

from alembic import op

revision = "0013_stock"
down_revision = "0012_table_plan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "alter table products add column low_stock_milli int "
        "check (low_stock_milli is null or low_stock_milli >= 0)"
    )
    op.execute(
        "alter table stock_ledger add column note text "
        "check (note is null or char_length(note) <= 200)"
    )


def downgrade() -> None:
    op.execute("alter table stock_ledger drop column if exists note")
    op.execute("alter table products drop column if exists low_stock_milli")
