"""Gift cards (M12.3, PRD 13.6): a card the customer pays for, with a 12-digit number unique in
the shop, the amount paid, how it was paid and an expiry date; an append-only book of what
went on and off it (issue, redeem, refund). A sale may be paid partly with one («بطاقة هدية»).
Additive only.

Revision ID: 0025_gift_cards
Revises: 0024_stamp_cards
"""

from alembic import op

revision = "0025_gift_cards"
down_revision = "0024_stamp_cards"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _rls(table: str) -> None:
    op.execute(f"alter table {table} enable row level security")
    op.execute(f"alter table {table} force row level security")
    op.execute(
        f"create policy tenant_isolation on {table} "
        f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
    )


def upgrade() -> None:
    op.execute(
        """
        create table gift_cards (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          code text not null check (code ~ '^[0-9]{12}$'),
          amount int not null check (amount between 100 and 1000000),
          paid_method text not null check (paid_method in ('cash', 'card', 'transfer')),
          session_id uuid,
          customer_id uuid,
          expires_at timestamptz not null,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          unique (tenant_id, code),
          unique (tenant_id, id),
          foreign key (tenant_id, customer_id) references customers (tenant_id, id)
        )
        """
    )
    _rls("gift_cards")
    # A card is never edited or deleted: its balance lives in the book.
    op.execute(f"grant select, insert on gift_cards to {APP}")
    op.execute(
        """
        create table gift_card_ledger (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          card_id uuid not null,
          kind text not null check (kind in ('issue', 'redeem', 'refund')),
          amount int not null check (amount <> 0),
          order_id uuid,
          created_by uuid not null,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, card_id) references gift_cards (tenant_id, id),
          check ((kind in ('issue', 'refund')) = (amount > 0))
        )
        """
    )
    op.execute("create index gift_card_ledger_card_idx on gift_card_ledger (tenant_id, card_id)")
    op.execute("create index gift_card_ledger_order_idx on gift_card_ledger (tenant_id, order_id)")
    _rls("gift_card_ledger")
    op.execute(f"grant select, insert on gift_card_ledger to {APP}")
    op.execute("alter table payments drop constraint payments_method_check")
    op.execute(
        "alter table payments add constraint payments_method_check "
        "check (method in ('cash', 'card', 'transfer', 'credit', 'points', 'gift_card'))"
    )


def downgrade() -> None:
    op.execute("drop table if exists gift_card_ledger")
    op.execute("drop table if exists gift_cards")
