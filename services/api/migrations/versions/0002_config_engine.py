"""Config engine storage: draft + published pointer, immutable version history, and
records for fully custom entities (PRD 9). All tenant tables, RLS forced.

Revision ID: 0002_config_engine
Revises: 0001_core
"""

from alembic import op

revision = "0002_config_engine"
down_revision = "0001_core"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("tenant_configs", "config_versions", "records")


def _execute_script(sql: str) -> None:
    for statement in sql.split(";\n"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    _execute_script(
        """
        create table tenant_configs (
          tenant_id uuid primary key references tenants(id) on delete cascade,
          draft jsonb not null,
          draft_version int not null default 1,
          published_version int not null default 0,
          updated_at timestamptz not null default now(),
          updated_by uuid
        );

        create table config_versions (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          version int not null check (version >= 1),
          config jsonb not null,
          source text not null check (source in ('user', 'ai', 'template', 'restore')),
          created_by uuid,
          created_at timestamptz not null default now(),
          unique (tenant_id, version)
        );
        create index config_versions_tenant_idx on config_versions (tenant_id, version desc);

        create table records (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          entity text not null check (entity ~ '^[a-z][a-z0-9_]{0,39}$'),
          data jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz
        );
        create index records_tenant_entity_idx on records (tenant_id, entity, id desc);
        create index records_data_gin on records using gin (data jsonb_path_ops)
        """
    )
    for table in TABLES:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
    op.execute(f"grant select, insert, update on tenant_configs to {APP}")
    op.execute(f"grant select, insert on config_versions to {APP}")  # history is immutable
    op.execute(f"grant select, insert, update on records to {APP}")  # delete = soft delete


def downgrade() -> None:
    op.execute("drop table if exists records, config_versions, tenant_configs cascade")
