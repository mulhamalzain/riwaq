"""M16.1 (PRD 13.15, 16, Path 23): TOTP columns on users and suspension metadata on tenants.

Revision ID: 0041_platform_admin_totp
Revises: 0040_contact_leads
"""

from alembic import op

revision = "0041_platform_admin_totp"
down_revision = "0040_contact_leads"
branch_labels = None
depends_on = None

APP = "riwaq_app"


def upgrade() -> None:
    op.execute(
        """
        alter table users
          add column if not exists totp_secret text null,
          add column if not exists totp_enabled boolean not null default false
        """
    )
    op.execute(
        """
        alter table tenants
          add column if not exists suspended_reason text not null default '',
          add column if not exists suspended_at timestamptz null
        """
    )
    op.execute(f"grant update (totp_secret, totp_enabled) on users to {APP}")
    op.execute(f"grant update (status, suspended_reason, suspended_at) on tenants to {APP}")
    op.execute(f"grant select, update on refresh_tokens to {APP}")


def downgrade() -> None:
    op.execute(
        """
        alter table tenants
          drop column if exists suspended_at,
          drop column if exists suspended_reason
        """
    )
    op.execute(
        """
        alter table users
          drop column if exists totp_enabled,
          drop column if exists totp_secret
        """
    )
