"""Recipes (M11.4, PRD 13.5 «الوصفات»): a product made of other products (its ingredients). Each
line keeps the amount in the unit the owner chose (g, kg, ml, l, piece) and the same amount in
the ingredient's own stock unit (thousandths of a piece, or grams/millilitres for goods sold by
weight), so a sale deducts without converting again. Lines are replaced as a whole when saved.

Revision ID: 0016_recipes
Revises: 0015_stock_counts
"""

from alembic import op

revision = "0016_recipes"
down_revision = "0015_stock_counts"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        create table recipe_lines (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          product_id uuid not null,
          ingredient_id uuid not null,
          qty_milli int not null check (qty_milli > 0),
          unit text not null check (unit in ('g', 'kg', 'ml', 'l', 'piece')),
          stock_milli int not null check (stock_milli > 0),
          sort int not null default 0,
          unique (product_id, ingredient_id),
          check (product_id <> ingredient_id),
          foreign key (tenant_id, product_id) references products (tenant_id, id),
          foreign key (tenant_id, ingredient_id) references products (tenant_id, id)
        )
        """
    )
    op.execute("create index recipe_lines_product_idx on recipe_lines (tenant_id, product_id)")
    op.execute("alter table recipe_lines enable row level security")
    op.execute("alter table recipe_lines force row level security")
    op.execute(
        "create policy tenant_isolation on recipe_lines "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )
    # A recipe is edited by replacing its lines; nothing financial lives here.
    op.execute(f"grant select, insert, update, delete on recipe_lines to {APP}")


def downgrade() -> None:
    op.execute("drop table if exists recipe_lines")
