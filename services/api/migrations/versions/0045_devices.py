"""M17.1 (PRD 15.2): devices and device_jobs tables with FORCE RLS.

Revision ID: 0045_devices
Revises: 0044_announcements
"""

from alembic import op

revision = "0045_devices"
down_revision = "0044_announcements"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table devices (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid null,
          name text not null check (char_length(name) between 1 and 120),
          kind text not null check (
            kind in ('receipt_printer', 'kitchen_printer', 'label_printer', 'cash_drawer', 'scale')
          ),
          connection_type text not null default 'fake' check (
            connection_type in ('bridge_network', 'bridge_usb', 'bridge_serial', 'fake')
          ),
          address text not null default '' check (char_length(address) <= 200),
          paper_width_mm int not null default 80 check (paper_width_mm in (58, 80)),
          pairing_code text not null check (char_length(pairing_code) = 6),
          is_default boolean not null default false,
          status text not null default 'connected' check (status in ('connected', 'disconnected')),
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (tenant_id, id),
          foreign key (tenant_id, branch_id) references branches(tenant_id, id) on delete set null
        )
        """
    )
    op.execute("create index ix_devices_tenant on devices(tenant_id, created_at desc)")
    op.execute("alter table devices enable row level security")
    op.execute("alter table devices force row level security")
    op.execute(
        f"create policy tenant_isolation on devices "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on devices to {APP}")

    op.execute(
        """
        create table device_jobs (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          device_id uuid not null,
          job_type text not null check (
            job_type in ('print_receipt', 'print_test', 'open_drawer', 'read_scale')
          ),
          status text not null check (status in ('completed', 'failed')),
          payload_json jsonb not null default '{}'::jsonb,
          result_json jsonb not null default '{}'::jsonb,
          created_by uuid null references users(id) on delete set null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, device_id) references devices(tenant_id, id) on delete cascade
        )
        """
    )
    op.execute("create index ix_device_jobs_tenant on device_jobs(tenant_id, created_at desc)")
    op.execute("alter table device_jobs enable row level security")
    op.execute("alter table device_jobs force row level security")
    op.execute(
        f"create policy tenant_isolation on device_jobs "
        f"using (tenant_id = {CURRENT_TENANT}) "
        f"with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert on device_jobs to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists device_jobs")
    op.execute("drop table if exists devices")
