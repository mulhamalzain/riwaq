"""Appointments (M9.4, PRD 13.8): the time each booking takes from its service provider. The
database refuses two overlapping bookings for the same provider with an exclusion constraint.
Additive only.

Revision ID: 0008_appointments
Revises: 0007_board_actions
"""

from alembic import op

revision = "0008_appointments"
down_revision = "0007_board_actions"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    # btree_gist lets one constraint compare the tenant and provider (=) and the time (&&).
    op.execute("create extension if not exists btree_gist")
    # One row per live booking, keyed by its record. A deleted booking has no row.
    op.execute(
        """
        create table appointments (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          entity text not null,
          provider text not null,
          during tstzrange not null check (not isempty(during)),
          constraint appointments_no_overlap exclude using gist (
            tenant_id with =, entity with =, provider with =, during with &&
          )
        )
        """
    )
    op.execute("alter table appointments enable row level security")
    op.execute("alter table appointments force row level security")
    op.execute(
        "create policy tenant_isolation on appointments "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    op.execute(f"grant select, insert, update, delete on appointments to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists appointments")
