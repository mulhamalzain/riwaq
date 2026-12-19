"""M15.3 (PRD 12, 16): Public contact leads table (platform table, append-only for app role).

Revision ID: 0040_contact_leads
Revises: 0039_report_schedules
"""

from alembic import op

revision = "0040_contact_leads"
down_revision = "0039_report_schedules"
branch_labels = None
depends_on = None

APP = "riwaq_app"


def upgrade() -> None:
    op.execute(
        """
        create table contact_leads (
          id uuid primary key,
          name text not null check (char_length(name) between 1 and 120),
          phone text not null check (char_length(phone) between 7 and 32),
          business_name text not null check (char_length(business_name) between 1 and 160),
          business_type text not null check (char_length(business_type) between 1 and 80),
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute("create index ix_contact_leads_created on contact_leads(created_at desc)")
    op.execute(f"grant select, insert on contact_leads to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists contact_leads")
