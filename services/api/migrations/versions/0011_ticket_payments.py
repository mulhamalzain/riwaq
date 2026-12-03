"""Paying a table's order (M10.4): which sale paid each ticket item, and which ticket a sale
belongs to. Additive only.

Revision ID: 0011_ticket_payments
Revises: 0010_tickets
"""

from alembic import op

revision = "0011_ticket_payments"
down_revision = "0010_tickets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table ticket_items add column paid_order_id uuid")
    op.execute("alter table orders add column ticket_id uuid")
    op.execute(
        "create index orders_ticket_idx on orders (tenant_id, ticket_id) "
        "where ticket_id is not null"
    )


def downgrade() -> None:
    op.execute("drop index if exists orders_ticket_idx")
    op.execute("alter table orders drop column if exists ticket_id")
    op.execute("alter table ticket_items drop column if exists paid_order_id")
