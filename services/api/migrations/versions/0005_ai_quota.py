"""Assistant quota (PRD 10.3, owner spec 2026-11-20): plans hold the daily limits as data;
per-tenant daily counters (Riyadh day) under RLS; append-only call log without user text.

Revision ID: 0005_ai_quota
Revises: 0004_zatca
"""

from alembic import op

revision = "0005_ai_quota"
down_revision = "0004_zatca"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _execute_script(sql: str) -> None:
    for statement in sql.split(";\n"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    _execute_script(
        """
        create table plans (
          key text primary key check (key ~ '^[a-z][a-z0-9_]{0,39}$'),
          name text not null check (length(name) between 1 and 60),
          ai_edits_per_day int not null check (ai_edits_per_day >= 0),
          ai_questions_per_day int not null check (ai_questions_per_day >= 0),
          created_at timestamptz not null default now()
        );
        insert into plans (key, name, ai_edits_per_day, ai_questions_per_day) values
          ('start', 'البداية', 30, 100),
          ('growth', 'النمو', 200, 100);
        alter table tenants add column plan_key text not null default 'start'
          references plans(key);

        create table ai_usage_daily (
          tenant_id uuid not null references tenants(id) on delete cascade,
          day date not null,
          kind text not null check (kind in ('edit', 'question')),
          used int not null check (used >= 0),
          primary key (tenant_id, day, kind)
        );

        create table ai_calls (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          user_id uuid not null,
          kind text not null check (kind in ('edit', 'question', 'refused', 'error')),
          provider text not null check (length(provider) <= 40),
          model text not null check (length(model) <= 120),
          duration_ms int not null check (duration_ms >= 0),
          ok boolean not null,
          created_at timestamptz not null default now()
        );
        create index ai_calls_tenant_idx on ai_calls (tenant_id, created_at desc)
        """
    )
    for table in ("ai_usage_daily", "ai_calls"):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
    op.execute(f"grant select on plans to {APP}")
    op.execute(f"grant select, insert, update on ai_usage_daily to {APP}")
    op.execute(f"grant select, insert on ai_calls to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists ai_calls, ai_usage_daily cascade")
    op.execute("alter table tenants drop column if exists plan_key")
    op.execute("drop table if exists plans")
