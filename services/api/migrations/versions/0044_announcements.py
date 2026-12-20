"""M16.6 (PRD 13.15): platform_announcements and platform_template_overrides.

Revision ID: 0044_announcements
Revises: 0043_billing_subscriptions
"""

from alembic import op

revision = "0044_announcements"
down_revision = "0043_billing_subscriptions"
branch_labels = None
depends_on = None

APP = "riwaq_app"


def upgrade() -> None:
    op.execute(
        """
        create table platform_announcements (
          id uuid primary key,
          title text not null check (char_length(title) between 1 and 160),
          body text not null check (char_length(body) between 1 and 500),
          kind text not null default 'info' check (kind in ('info', 'warning', 'update')),
          target_plan text not null default 'all' check (target_plan in ('all', 'start', 'growth')),
          starts_at timestamptz not null default now(),
          ends_at timestamptz null,
          active boolean not null default true,
          created_by uuid null references users(id) on delete set null,
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute(f"grant select, insert, update, delete on platform_announcements to {APP}")

    op.execute(
        """
        create table platform_template_overrides (
          key text primary key,
          name text not null check (char_length(name) between 1 and 120),
          description text not null default '' check (char_length(description) <= 400),
          updated_by uuid null references users(id) on delete set null,
          updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(f"grant select, insert, update on platform_template_overrides to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists platform_template_overrides")
    op.execute("drop table if exists platform_announcements")
