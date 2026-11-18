"""ZATCA devices and signed documents (PRD 14.2). Signed XML is immutable: the app role may
update only the reporting status columns (column-level grants).

Revision ID: 0004_zatca
Revises: 0003_pos
"""

from alembic import op

revision = "0004_zatca"
down_revision = "0003_pos"
branch_labels = None
depends_on = None

APP = "riwaq_app"
CURRENT_TENANT = "nullif(current_setting('app.tenant_id', true), '')::uuid"


def _execute_script(sql: str) -> None:
    for statement in sql.split(";\n"):
        if statement.strip():
            op.execute(statement)


def upgrade() -> None:
    _execute_script(
        """
        create table zatca_devices (
          id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          branch_id uuid not null,
          egs_serial text not null,
          environment text not null check (environment in ('simulator', 'sandbox', 'production')),
          private_key_enc bytea not null,
          csr text not null,
          certificate text not null,
          icv bigint not null default 0,
          last_hash text not null,
          created_at timestamptz not null default now(),
          unique (tenant_id, id),
          unique (tenant_id, branch_id),
          foreign key (tenant_id, branch_id) references branches (tenant_id, id)
        );

        create table zatca_documents (
          invoice_id uuid primary key,
          tenant_id uuid not null references tenants(id) on delete cascade,
          device_id uuid,
          icv bigint,
          uuid uuid not null,
          hash text,
          pih text,
          xml text,
          qr text,
          status text not null check (status in ('not_registered', 'pending', 'accepted',
                                                 'accepted_warnings', 'rejected')),
          attempts int not null default 0,
          last_error text,
          reported_at timestamptz,
          created_at timestamptz not null default now(),
          foreign key (tenant_id, invoice_id) references invoices (tenant_id, id),
          foreign key (tenant_id, device_id) references zatca_devices (tenant_id, id)
        );
        create index zatca_documents_status_idx on zatca_documents (tenant_id, status, created_at)
        """
    )
    for table in ("zatca_devices", "zatca_documents"):
        op.execute(f"alter table {table} enable row level security")
        op.execute(f"alter table {table} force row level security")
        op.execute(
            f"create policy tenant_isolation on {table} "
            f"using (tenant_id = {CURRENT_TENANT}) with check (tenant_id = {CURRENT_TENANT})"
        )
    op.execute(f"grant select, insert on zatca_devices, zatca_documents to {APP}")
    op.execute(f"grant update (icv, last_hash) on zatca_devices to {APP}")
    op.execute(
        f"grant update (status, attempts, last_error, reported_at) on zatca_documents to {APP}"
    )
    # Tenant profile fields the owner can edit (VAT/CR) — tenants is a platform table.


def downgrade() -> None:
    op.execute("drop table if exists zatca_documents, zatca_devices cascade")
