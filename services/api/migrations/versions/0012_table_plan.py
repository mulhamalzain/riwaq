"""Visual table plan (M10.7, PRD 13.8): each table's place on its section's grid (12 columns by
8 rows) and its shape. Existing tables get distinct places first, in their current order, so the
"one table per place" index can be created. Additive only.

Revision ID: 0012_table_plan
Revises: 0011_ticket_payments
"""

from alembic import op

revision = "0012_table_plan"
down_revision = "0011_ticket_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "alter table dining_tables add column shape text not null default 'square' "
        "check (shape in ('square', 'round', 'rect'))"
    )
    op.execute(
        "alter table dining_tables add column x int not null default 0 check (x between 0 and 11)"
    )
    op.execute(
        "alter table dining_tables add column y int not null default 0 check (y between 0 and 7)"
    )
    op.execute(
        """
        update dining_tables d set x = (p.n % 12), y = least(p.n / 12, 7)
        from (
          select id, row_number() over (partition by tenant_id, section_id order by sort, id) - 1
            as n
          from dining_tables
        ) p
        where p.id = d.id
        """
    )
    op.execute(
        "create unique index dining_tables_one_per_place on dining_tables "
        "(tenant_id, coalesce(section_id, '00000000-0000-0000-0000-000000000000'::uuid), x, y) "
        "where deleted_at is null"
    )


def downgrade() -> None:
    op.execute("drop index if exists dining_tables_one_per_place")
    op.execute("alter table dining_tables drop column if exists y")
    op.execute("alter table dining_tables drop column if exists x")
    op.execute("alter table dining_tables drop column if exists shape")
