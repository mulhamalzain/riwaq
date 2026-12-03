"""Waste (M11.2, PRD 13.5): a product may carry its cost (per piece, or per kilo when sold by
weight), and a ledger row keeps the cost it had at that moment, so a later change does not
rewrite the value of past waste. The ledger accepts the movement kinds of the PRD (waste, count,
transfer, production); the old kinds stay valid. Additive: the check only widens.

Revision ID: 0014_waste
Revises: 0013_stock
"""

from alembic import op

revision = "0014_waste"
down_revision = "0013_stock"
branch_labels = None
depends_on = None

KINDS = "'sale', 'refund', 'adjust', 'purchase', 'waste', 'count', 'transfer', 'production'"


def upgrade() -> None:
    op.execute("alter table products add column cost int check (cost is null or cost >= 0)")
    op.execute(
        "alter table stock_ledger add column unit_cost int "
        "check (unit_cost is null or unit_cost >= 0)"
    )
    op.execute("alter table stock_ledger drop constraint stock_ledger_reason_check")
    op.execute(
        f"alter table stock_ledger add constraint stock_ledger_reason_check "
        f"check (reason in ({KINDS}))"
    )


def downgrade() -> None:
    op.execute("alter table stock_ledger drop column if exists unit_cost")
    op.execute("alter table products drop column if exists cost")
