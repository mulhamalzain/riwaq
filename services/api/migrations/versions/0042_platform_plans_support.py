"""M16.2 (PRD 12.1, 13.15, 13.16): dynamic plans pricing, contact_leads status,
support_tickets and feature_requests with forced RLS.

Revision ID: 0042_platform_plans_support
Revises: 0041_platform_admin_totp
"""

from alembic import op

revision = "0042_platform_plans_support"
down_revision = "0041_platform_admin_totp"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        alter table plans
          add column if not exists monthly_halalas integer not null default 14900,
          add column if not exists annual_halalas integer not null default 149000,
          add column if not exists extra_branch_halalas integer not null default 4900,
          add column if not exists max_products integer null,
          add column if not exists active boolean not null default true,
          add column if not exists updated_at timestamptz not null default now()
        """
    )
    op.execute(
        """
        update plans
        set monthly_halalas = 14900, annual_halalas = 149000, extra_branch_halalas = 4900,
            max_products = 1000
        where key = 'start'
        """
    )
    op.execute(
        """
        update plans
        set monthly_halalas = 29900, annual_halalas = 299000, extra_branch_halalas = 7900,
            max_products = null
        where key = 'growth'
        """
    )
    op.execute(f"grant select, update on plans to {APP}")

    op.execute(
        """
        alter table contact_leads
          add column if not exists status text not null default 'new'
            check (status in ('new', 'contacted', 'closed')),
          add column if not exists notes text not null default ''
        """
    )
    op.execute(f"grant select, insert, update (status, notes) on contact_leads to {APP}")

    op.execute(
        """
        create table support_tickets (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          user_id uuid null references users(id) on delete set null,
          subject text not null check (char_length(subject) between 1 and 160),
          details text not null check (char_length(details) between 1 and 2000),
          diagnostics jsonb not null default '{}',
          status text not null default 'open'
            check (status in ('open', 'in_progress', 'resolved', 'closed')),
          admin_reply text not null default '',
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        "create index ix_support_tickets_tenant on support_tickets(tenant_id, created_at desc)"
    )
    op.execute("alter table support_tickets enable row level security")
    op.execute("alter table support_tickets force row level security")
    op.execute(
        f"create policy tenant_isolation on support_tickets "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on support_tickets to {APP}")

    op.execute(
        """
        create table feature_requests (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          user_id uuid null references users(id) on delete set null,
          title text not null check (char_length(title) between 1 and 240),
          source text not null default 'merchant' check (source in ('merchant', 'assistant')),
          status text not null default 'new'
            check (status in ('new', 'planned', 'shipped', 'declined')),
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute(
        "create index ix_feature_requests_tenant on feature_requests(tenant_id, created_at desc)"
    )
    op.execute("alter table feature_requests enable row level security")
    op.execute("alter table feature_requests force row level security")
    op.execute(
        f"create policy tenant_isolation on feature_requests "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on feature_requests to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists feature_requests")
    op.execute("drop table if exists support_tickets")
    op.execute(
        "alter table contact_leads drop column if exists notes, drop column if exists status"
    )
    op.execute(
        """
        alter table plans
          drop column if exists updated_at,
          drop column if exists active,
          drop column if exists max_products,
          drop column if exists extra_branch_halalas,
          drop column if exists annual_halalas,
          drop column if exists monthly_halalas
        """
    )
