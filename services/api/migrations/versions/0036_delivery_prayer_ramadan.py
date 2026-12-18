"""M13.6 (PRD 13.7, 13.13): delivery zones, curbside, prayer-time auto-pause, Ramadan mode,
and delivery/curbside fields on `online_orders`. Additive only; one SQL statement per
`op.execute` for asyncpg.

Revision ID: 0036_delivery_prayer_ramadan
Revises: 0035_bookings_customer_portal
"""

from alembic import op

revision = "0036_delivery_prayer_ramadan"
down_revision = "0035_bookings_customer_portal"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table delivery_zones (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          name text not null check (char_length(name) between 1 and 80),
          fee_halalas int not null default 0 check (fee_halalas >= 0),
          min_order_halalas int not null default 0 check (min_order_halalas >= 0),
          active boolean not null default true,
          created_at timestamptz not null default now()
        )
        """
    )
    op.execute("alter table delivery_zones enable row level security")
    op.execute("alter table delivery_zones force row level security")
    op.execute(
        "create policy tenant_isolation on delivery_zones "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on delivery_zones to {APP}")

    op.execute(
        "alter table storefront_settings "
        "add column curbside_enabled boolean not null default false, "
        "add column prayer_pause_enabled boolean not null default false, "
        "add column prayer_city text not null default 'riyadh', "
        "add column prayer_pause_minutes int not null default 20 "
        "check (prayer_pause_minutes between 10 and 45), "
        "add column ramadan_mode_enabled boolean not null default false, "
        "add column ramadan_opens text "
        "check (ramadan_opens is null or ramadan_opens ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'), "
        "add column ramadan_closes text "
        "check (ramadan_closes is null or ramadan_closes ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'), "
        "add column ramadan_category_ids jsonb not null default '[]'::jsonb"
    )

    op.execute(
        "alter table online_orders drop constraint if exists online_orders_fulfillment_check"
    )
    op.execute(
        "alter table online_orders add constraint online_orders_fulfillment_check "
        "check (fulfillment in ('pickup', 'table', 'delivery', 'curbside'))"
    )
    op.execute(
        "alter table online_orders "
        "add column delivery_zone_id uuid references delivery_zones(id), "
        "add column delivery_zone_name text, "
        "add column delivery_address text not null default '' "
        "check (char_length(delivery_address) <= 300), "
        "add column delivery_fee_halalas int not null default 0 check (delivery_fee_halalas >= 0), "
        "add column car_plate text not null default '' check (char_length(car_plate) <= 30), "
        "add column car_color text not null default '' check (char_length(car_color) <= 30)"
    )


def downgrade() -> None:
    op.execute(
        "alter table online_orders "
        "drop column if exists car_color, "
        "drop column if exists car_plate, "
        "drop column if exists delivery_fee_halalas, "
        "drop column if exists delivery_address, "
        "drop column if exists delivery_zone_name, "
        "drop column if exists delivery_zone_id"
    )
    op.execute(
        "alter table online_orders drop constraint if exists online_orders_fulfillment_check"
    )
    op.execute(
        "alter table online_orders add constraint online_orders_fulfillment_check "
        "check (fulfillment in ('pickup', 'table'))"
    )
    op.execute(
        "alter table storefront_settings "
        "drop column if exists ramadan_category_ids, "
        "drop column if exists ramadan_closes, "
        "drop column if exists ramadan_opens, "
        "drop column if exists ramadan_mode_enabled, "
        "drop column if exists prayer_pause_minutes, "
        "drop column if exists prayer_city, "
        "drop column if exists prayer_pause_enabled, "
        "drop column if exists curbside_enabled"
    )
    op.execute("drop table if exists delivery_zones")
