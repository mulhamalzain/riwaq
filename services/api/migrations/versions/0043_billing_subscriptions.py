"""M16.4 (PRD 13.17, 14): tenant_subscriptions, subscription_events, subscription_invoices
with forced RLS.

Revision ID: 0043_billing_subscriptions
Revises: 0042_platform_plans_support
"""

from alembic import op

revision = "0043_billing_subscriptions"
down_revision = "0042_platform_plans_support"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table tenant_subscriptions (
          tenant_id uuid primary key references tenants(id) on delete cascade,
          plan_key text not null references plans(key),
          cycle text not null default 'monthly' check (cycle in ('monthly', 'annual')),
          branches_count int not null default 1 check (branches_count >= 1),
          status text not null default 'trial'
            check (status in ('trial', 'active', 'past_due', 'canceled', 'read_only')),
          provider text not null default 'fake' check (provider in ('fake', 'moyasar', 'tap')),
          payment_method_label text not null default '',
          payment_token text not null default '',
          current_period_start timestamptz not null default now(),
          current_period_end timestamptz not null default (now() + interval '14 days'),
          grace_until timestamptz null,
          cancel_reason text not null default '',
          canceled_at timestamptz null,
          updated_at timestamptz not null default now()
        )
        """
    )
    op.execute("alter table tenant_subscriptions enable row level security")
    op.execute("alter table tenant_subscriptions force row level security")
    op.execute(
        f"create policy tenant_isolation on tenant_subscriptions "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on tenant_subscriptions to {APP}")

    op.execute(
        """
        create table subscription_events (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          event_key text not null check (char_length(event_key) between 1 and 160),
          provider text not null check (provider in ('fake', 'moyasar', 'tap')),
          event_type text not null,
          amount_halalas int not null default 0,
          payload jsonb not null default '{}',
          created_at timestamptz not null default now(),
          unique (tenant_id, event_key)
        )
        """
    )
    op.execute(
        "create index ix_subscription_events_tenant "
        "on subscription_events(tenant_id, created_at desc)"
    )
    op.execute("alter table subscription_events enable row level security")
    op.execute("alter table subscription_events force row level security")
    op.execute(
        f"create policy tenant_isolation on subscription_events "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on subscription_events to {APP}")

    op.execute(
        """
        create table subscription_invoices (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          seq bigint not null,
          invoice_number text not null,
          plan_key text not null,
          cycle text not null,
          branches_count int not null,
          net_halalas int not null,
          vat_halalas int not null,
          gross_halalas int not null,
          payment_ref text not null default '',
          issued_at timestamptz not null default now(),
          unique (tenant_id, id),
          unique (tenant_id, seq)
        )
        """
    )
    op.execute(
        "create index ix_subscription_invoices_tenant on subscription_invoices(tenant_id, seq desc)"
    )
    op.execute("alter table subscription_invoices enable row level security")
    op.execute("alter table subscription_invoices force row level security")
    op.execute(
        f"create policy tenant_isolation on subscription_invoices "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on subscription_invoices to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists subscription_invoices")
    op.execute("drop table if exists subscription_events")
    op.execute("drop table if exists tenant_subscriptions")
