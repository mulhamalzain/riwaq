"""M12.9 (security, owner 2026-12-15): an offline sale may be dated up to 7 days back, so a
promotion must be judged by whether it was ON at the sale's time. Keeps every stop and restart in
an append-only book (a restart never reopens the time it was stopped), the last stop time on the
promotion for display, and whether each use came from an offline sale (the owner's report).
Additive only.

Revision ID: 0030_promotion_switches
Revises: 0029_promotions
"""

from alembic import op

revision = "0030_promotion_switches"
down_revision = "0029_promotions"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute("alter table promotions add column stopped_at timestamptz")
    op.execute(f"grant update (active, stopped_at) on promotions to {APP}")
    op.execute(
        """
        create table promotion_switches (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          promotion_id uuid not null,
          active boolean not null,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, promotion_id) references promotions (tenant_id, id)
            on delete cascade
        )
        """
    )
    op.execute(
        "create index promotion_switches_idx on promotion_switches (tenant_id, promotion_id, "
        "created_at)"
    )
    op.execute("alter table promotion_switches enable row level security")
    op.execute("alter table promotion_switches force row level security")
    op.execute(
        "create policy tenant_isolation on promotion_switches "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on promotion_switches to {APP}")
    op.execute("alter table promotion_uses add column offline boolean not null default false")


def downgrade() -> None:
    op.execute("alter table promotion_uses drop column if exists offline")
    op.execute("drop table if exists promotion_switches")
    op.execute("alter table promotions drop column if exists stopped_at")
