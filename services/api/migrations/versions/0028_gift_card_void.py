"""Cancel a gift card (owner batch 2026-12-14): a «void» row in the card's book takes off what is
left, with the reason the cashier typed. Additive: one new kind and one new column.

Revision ID: 0028_gift_card_void
Revises: 0027_refund_loyalty
"""

from alembic import op

revision = "0028_gift_card_void"
down_revision = "0027_refund_loyalty"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table gift_card_ledger drop constraint gift_card_ledger_kind_check")
    op.execute(
        "alter table gift_card_ledger add constraint gift_card_ledger_kind_check "
        "check (kind in ('issue', 'redeem', 'refund', 'void'))"
    )
    op.execute(
        "alter table gift_card_ledger add column reason text "
        "check (reason is null or length(reason) <= 300)"
    )


def downgrade() -> None:
    op.execute("alter table gift_card_ledger drop column reason")
