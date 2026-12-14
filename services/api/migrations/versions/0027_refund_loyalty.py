"""M12.5: say what each stamp and code-use row is, so a refund can take back earned stamps,
give a used full card back, and give a code its use back. Additive: one new column on each
book, existing rows filled from what they already mean (a negative stamp row was a reward).

Revision ID: 0027_refund_loyalty
Revises: 0026_coupons
"""

from alembic import op

revision = "0027_refund_loyalty"
down_revision = "0026_coupons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table stamp_ledger add column kind text not null default 'earn'")
    op.execute("update stamp_ledger set kind = 'redeem' where stamps < 0")
    op.execute(
        "alter table stamp_ledger add constraint stamp_ledger_kind_check "
        "check (kind in ('earn', 'redeem', 'reverse', 'return') "
        "and (kind in ('earn', 'return')) = (stamps > 0))"
    )
    op.execute("alter table coupon_uses add column kind text not null default 'use'")
    op.execute(
        "alter table coupon_uses add constraint coupon_uses_kind_check "
        "check (kind in ('use', 'return'))"
    )


def downgrade() -> None:
    op.execute("alter table coupon_uses drop column kind")
    op.execute("alter table stamp_ledger drop column kind")
