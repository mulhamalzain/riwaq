"""Cancelling a purchase order or a transfer (M11.12) keeps who, when and why. Additive only.

Revision ID: 0021_cancel_reasons
Revises: 0020_branch_settings
"""

from alembic import op

revision = "0021_cancel_reasons"
down_revision = "0020_branch_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("purchase_orders", "transfers"):
        op.execute(
            f"alter table {table} add column cancel_reason text "
            "check (cancel_reason is null or char_length(cancel_reason) <= 200)"
        )
        op.execute(f"alter table {table} add column cancelled_at timestamptz")
        op.execute(f"alter table {table} add column cancelled_by uuid")


def downgrade() -> None:
    for table in ("purchase_orders", "transfers"):
        op.execute(f"alter table {table} drop column if exists cancelled_by")
        op.execute(f"alter table {table} drop column if exists cancelled_at")
        op.execute(f"alter table {table} drop column if exists cancel_reason")
