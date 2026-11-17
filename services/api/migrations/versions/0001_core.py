"""Core identity and tenancy: tenants, users, auth tokens, branches, roles,
memberships, audit log. Tenant tables get FORCED row level security.

Revision ID: 0001_core
Revises:
"""

from alembic import op

revision = "0001_core"
down_revision = None
branch_labels = None
depends_on = None

APP = "riwaq_app"
TENANT_TABLES = ("branches", "roles", "memberships", "audit_log")
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _execute_script(sql: str) -> None:
    """asyncpg runs one statement per call; split a plain DDL script (no $$ bodies)."""
    for statement in sql.split(";\n"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    _execute_script(
        """
        create table tenants (
          id uuid primary key,
          name text not null check (length(name) between 1 and 120),
          business_type text not null check (length(business_type) between 1 and 60),
          status text not null default 'active'
            check (status in ('active', 'suspended', 'read_only')),
          vat_number text check (vat_number ~ '^3[0-9]{13}3$'),
          cr_number text check (cr_number ~ '^[0-9]{10}$'),
          settings jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          deleted_at timestamptz
        );

        create table users (
          id uuid primary key,
          phone text unique check (phone ~ '^05[0-9]{8}$'),
          email text check (email = lower(email) and length(email) <= 254),
          password_hash text,
          display_name text not null default '' check (length(display_name) <= 120),
          is_platform_admin boolean not null default false,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          deleted_at timestamptz,
          check (phone is not null or email is not null)
        );
        create unique index users_email_key on users (email) where email is not null;

        create table refresh_tokens (
          id uuid primary key,
          user_id uuid not null references users(id) on delete cascade,
          family_id uuid not null,
          token_hash text not null unique,
          tenant_id uuid references tenants(id) on delete cascade,
          expires_at timestamptz not null,
          revoked_at timestamptz,
          created_at timestamptz not null default now()
        );
        create index refresh_tokens_user_idx on refresh_tokens (user_id);
        create index refresh_tokens_family_idx on refresh_tokens (family_id);
        create index refresh_tokens_tenant_idx on refresh_tokens (tenant_id);

        create table otp_codes (
          id uuid primary key,
          phone text not null check (phone ~ '^05[0-9]{8}$'),
          code_hash text not null,
          attempts int not null default 0,
          expires_at timestamptz not null,
          consumed_at timestamptz,
          created_at timestamptz not null default now()
        );
        create index otp_codes_phone_idx on otp_codes (phone, created_at desc);

        create table branches (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (length(name) between 1 and 120),
          address text check (length(address) <= 300),
          cr_number text check (cr_number ~ '^[0-9]{10}$'),
          timezone text not null default 'Asia/Riyadh',
          attrs jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz,
          unique (tenant_id, id)
        );
        create index branches_tenant_idx on branches (tenant_id);

        create table roles (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          key text not null check (key ~ '^[a-z][a-z0-9_]{1,39}$'),
          name text not null check (length(name) between 1 and 60),
          permissions text[] not null default '{}',
          is_system boolean not null default false,
          attrs jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz,
          unique (tenant_id, key),
          unique (tenant_id, id)
        );
        create index roles_tenant_idx on roles (tenant_id);

        create table memberships (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          user_id uuid not null references users(id) on delete cascade,
          role_id uuid not null,
          branch_ids uuid[] not null default '{}',
          pin_hash text,
          status text not null default 'active' check (status in ('active', 'disabled')),
          attrs jsonb not null default '{}',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          created_by uuid,
          deleted_at timestamptz,
          unique (tenant_id, user_id),
          -- composite FK: a membership can only use a role of the same tenant
          foreign key (tenant_id, role_id) references roles (tenant_id, id)
        );
        create index memberships_tenant_idx on memberships (tenant_id);
        create index memberships_user_idx on memberships (user_id);
        create index memberships_role_idx on memberships (tenant_id, role_id);

        create table audit_log (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          at timestamptz not null default now(),
          actor_user_id uuid,
          device_id uuid,
          source text not null check (source in ('user', 'ai', 'template', 'system')),
          action text not null check (length(action) <= 80),
          entity text not null check (length(entity) <= 60),
          entity_id uuid,
          before jsonb,
          after jsonb
        );
        create index audit_log_tenant_at_idx on audit_log (tenant_id, at desc);
        """
    )

    for table in TENANT_TABLES:
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )

    op.execute(f"grant usage on schema public to {APP}")
    op.execute(
        f"grant select, insert, update, delete on tenants, users, refresh_tokens, otp_codes, "
        f"branches, roles, memberships to {APP}"
    )
    op.execute(f"grant select, insert on audit_log to {APP}")

    # Login needs "which tenants does this user belong to?" before any tenant context
    # exists. One narrow definer function answers exactly that, instead of letting the
    # app role bypass RLS. Runs as the migration owner (superuser / BYPASSRLS).
    op.execute(
        """
        create function auth_user_memberships(p_user uuid)
        returns table (tenant_id uuid, tenant_name text, tenant_status text, role_key text)
        language sql stable security definer
        set search_path = public, pg_temp
        as $$
          select m.tenant_id, t.name, t.status, r.key
          from memberships m
          join tenants t on t.id = m.tenant_id and t.deleted_at is null
          join roles r on r.id = m.role_id
          where m.user_id = p_user and m.deleted_at is null and m.status = 'active'
          order by t.created_at
        $$;
        """
    )
    op.execute("revoke all on function auth_user_memberships(uuid) from public")
    op.execute(f"grant execute on function auth_user_memberships(uuid) to {APP}")


def downgrade() -> None:
    op.execute("drop function if exists auth_user_memberships(uuid)")
    op.execute(
        "drop table if exists audit_log, memberships, roles, branches, otp_codes, "
        "refresh_tokens, users, tenants cascade"
    )
