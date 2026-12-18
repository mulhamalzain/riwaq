"""M13.5 «الحجز أونلاين وحساب العميل الاختياري» (PRD 13.7, 13.8):
- Booking settings on `storefront_settings`.
- `online_bookings` with `btree_gist` exclusion constraint (`online_bookings_no_overlap`).
- `customer_otp_codes` and `customer_addresses` under forced RLS.
- Nullable `customer_id` on `online_orders` so signed-in customers see their orders.

Revision ID: 0035_bookings_customer_portal
Revises: 0034_table_payments
"""

from alembic import op

revision = "0035_bookings_customer_portal"
down_revision = "0034_table_payments"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        "alter table storefront_settings "
        "add column bookings_enabled boolean not null default false, "
        "add column booking_slot_minutes int not null default 60 "
        "check (booking_slot_minutes between 15 and 240), "
        "add column booking_advance_days int not null default 14 "
        "check (booking_advance_days between 1 and 90)"
    )

    op.execute(
        """
        create table online_bookings (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          code text not null check (char_length(code) between 3 and 20),
          kind text not null check (kind in ('table', 'service')),
          resource_key text not null check (char_length(resource_key) between 1 and 80),
          resource_label text not null check (char_length(resource_label) between 1 and 120),
          service_name text,
          party_size int check (party_size is null or party_size between 1 and 30),
          during tstzrange not null,
          starts_at timestamptz not null,
          duration_minutes int not null check (duration_minutes between 15 and 240),
          guest_name text not null check (char_length(guest_name) between 1 and 120),
          guest_phone text not null check (char_length(guest_phone) between 9 and 20),
          notes text not null default '' check (char_length(notes) <= 240),
          status text not null default 'confirmed' check (
            status in ('confirmed', 'seated', 'completed', 'cancelled', 'no_show')
          ),
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (tenant_id, code),
          constraint online_bookings_no_overlap exclude using gist (
            tenant_id with =,
            kind with =,
            resource_key with =,
            during with &&
          ) where (status in ('confirmed', 'seated'))
        )
        """
    )
    op.execute("alter table online_bookings enable row level security")
    op.execute("alter table online_bookings force row level security")
    op.execute(
        "create policy tenant_isolation on online_bookings "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on online_bookings to {APP}")

    op.execute(
        """
        create table customer_otp_codes (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          phone text not null,
          code_hash text not null,
          attempts int not null default 0,
          expires_at timestamptz not null,
          used_at timestamptz,
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute("alter table customer_otp_codes enable row level security")
    op.execute("alter table customer_otp_codes force row level security")
    op.execute(
        "create policy tenant_isolation on customer_otp_codes "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update on customer_otp_codes to {APP}")

    op.execute(
        """
        create table customer_addresses (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          customer_id uuid not null references customers(id) on delete cascade,
          label text not null check (char_length(label) between 1 and 60),
          address text not null check (char_length(address) between 3 and 300),
          notes text not null default '' check (char_length(notes) <= 200),
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now()
        )
        """
    )
    op.execute("alter table customer_addresses enable row level security")
    op.execute("alter table customer_addresses force row level security")
    op.execute(
        "create policy tenant_isolation on customer_addresses "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on customer_addresses to {APP}")

    op.execute("alter table online_orders add column customer_id uuid references customers(id)")


def downgrade() -> None:
    op.execute("alter table online_orders drop column if exists customer_id")
    op.execute("drop table if exists customer_addresses")
    op.execute("drop table if exists customer_otp_codes")
    op.execute("drop table if exists online_bookings")
    op.execute(
        "alter table storefront_settings "
        "drop column if exists booking_advance_days, "
        "drop column if exists booking_slot_minutes, "
        "drop column if exists bookings_enabled"
    )
