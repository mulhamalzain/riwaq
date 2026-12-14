"""M12.6 «ملخص الصباح»: one summary per shop per day, kept so the model is asked at most once a
day (owner 2026-12-13). Stores the server-written lines, whether the model ordered them or the
server did alone, and how long the request took. Append-only. Additive only.

Revision ID: 0031_morning_summaries
Revises: 0030_promotion_switches
"""

from alembic import op

revision = "0031_morning_summaries"
down_revision = "0030_promotion_switches"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table morning_summaries (
          tenant_id uuid not null references tenants(id) on delete cascade,
          day date not null,
          lines jsonb not null,
          source text not null check (source in ('ai', 'fallback')),
          model text,
          duration_ms int,
          created_at timestamptz not null default now(),
          primary key (tenant_id, day)
        )
        """
    )
    op.execute("alter table morning_summaries enable row level security")
    op.execute("alter table morning_summaries force row level security")
    op.execute(
        "create policy tenant_isolation on morning_summaries "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on morning_summaries to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists morning_summaries")
