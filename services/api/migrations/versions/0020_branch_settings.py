"""Branch management (M11.11): working hours and on/off. A stopped branch takes no sales and no
transfers. Additive only.

Revision ID: 0020_branch_settings
Revises: 0019_transfers
"""

from alembic import op

revision = "0020_branch_settings"
down_revision = "0019_transfers"
branch_labels = None
depends_on = None

HHMM = r"'^([01][0-9]|2[0-3]):[0-5][0-9]$'"


def upgrade() -> None:
    op.execute("alter table branches add column active boolean not null default true")
    op.execute(f"alter table branches add column opens text check (opens ~ {HHMM})")
    op.execute(f"alter table branches add column closes text check (closes ~ {HHMM})")


def downgrade() -> None:
    op.execute("alter table branches drop column if exists closes")
    op.execute("alter table branches drop column if exists opens")
    op.execute("alter table branches drop column if exists active")
