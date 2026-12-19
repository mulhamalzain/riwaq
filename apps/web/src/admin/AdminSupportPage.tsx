import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

interface LeadRow {
  id: string;
  name: string;
  phone: string;
  business_name: string;
  business_type: string;
  status: string;
  notes: string;
}

interface TicketRow {
  id: string;
  tenant_id: string;
  tenant_name: string;
  subject: string;
  details: string;
  status: string;
  admin_reply: string;
}

interface FeatureRow {
  id: string;
  tenant_id: string;
  tenant_name: string;
  title: string;
  source: string;
  status: string;
}

export function AdminSupportPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [leads, setLeads] = useState<LeadRow[]>([]);
  const [tickets, setTickets] = useState<TicketRow[]>([]);
  const [features, setFeatures] = useState<FeatureRow[]>([]);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {};
    Promise.all([
      fetch('/api/v1/admin/leads', { headers }).then((r) => (r.ok ? r.json() : { items: [] })),
      fetch('/api/v1/admin/support/tickets', { headers }).then((r) =>
        r.ok ? r.json() : { items: [] },
      ),
      fetch('/api/v1/admin/support/feature-requests', { headers }).then((r) =>
        r.ok ? r.json() : { items: [] },
      ),
    ])
      .then(([l, tk, fr]) => {
        if (!active) return;
        setLeads((l as { items?: LeadRow[] }).items ?? []);
        setTickets((tk as { items?: TicketRow[] }).items ?? []);
        setFeatures((fr as { items?: FeatureRow[] }).items ?? []);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token, tick]);

  async function updateLeadStatus(id: string, status: string) {
    await fetch(`/api/v1/admin/leads/${id}`, {
      method: 'PATCH',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ status, notes: '' }),
    });
    setTick((n) => n + 1);
  }

  async function updateTicketStatus(tenantId: string, id: string, status: string) {
    await fetch(`/api/v1/admin/support/tickets/${tenantId}/${id}`, {
      method: 'PATCH',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ status, admin_reply: '' }),
    });
    setTick((n) => n + 1);
  }

  return (
    <AdminLayout>
      <div className="space-y-8">
        <h1 className="font-display text-2xl font-semibold text-text">
          {t('admin.support.title')}
        </h1>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-text">{t('admin.support.leadsTitle')}</h2>
          {leads.length === 0 ? (
            <p className="rounded-card border border-border bg-surface p-4 text-sm text-text-muted">
              {t('admin.support.empty')}
            </p>
          ) : (
            leads.map((lead) => (
              <article
                key={lead.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
              >
                <div>
                  <p className="font-medium text-text">
                    {lead.name} · {lead.business_name}
                  </p>
                  <p className="text-xs text-text-muted tabular-nums">
                    {lead.phone} · {lead.business_type}
                  </p>
                </div>
                <select
                  aria-label={lead.name}
                  value={lead.status}
                  onChange={(e) => void updateLeadStatus(lead.id, e.target.value)}
                  className="min-h-11 rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                >
                  <option value="new">{t('admin.support.statusNew')}</option>
                  <option value="contacted">{t('admin.support.statusContacted')}</option>
                  <option value="closed">{t('admin.support.statusClosed')}</option>
                </select>
              </article>
            ))
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-text">{t('admin.support.ticketsTitle')}</h2>
          {tickets.length === 0 ? (
            <p className="rounded-card border border-border bg-surface p-4 text-sm text-text-muted">
              {t('admin.support.empty')}
            </p>
          ) : (
            tickets.map((tk) => (
              <article
                key={tk.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
              >
                <div>
                  <p className="font-medium text-text">{tk.subject}</p>
                  <p className="text-xs text-text-muted">
                    {tk.tenant_name} · {tk.details}
                  </p>
                </div>
                <select
                  aria-label={tk.subject}
                  value={tk.status}
                  onChange={(e) => void updateTicketStatus(tk.tenant_id, tk.id, e.target.value)}
                  className="min-h-11 rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                >
                  <option value="open">{t('admin.support.ticketOpen')}</option>
                  <option value="in_progress">{t('admin.support.ticketInProgress')}</option>
                  <option value="resolved">{t('admin.support.ticketResolved')}</option>
                  <option value="closed">{t('admin.support.statusClosed')}</option>
                </select>
              </article>
            ))
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-lg font-semibold text-text">{t('admin.support.featuresTitle')}</h2>
          {features.length === 0 ? (
            <p className="rounded-card border border-border bg-surface p-4 text-sm text-text-muted">
              {t('admin.support.empty')}
            </p>
          ) : (
            features.map((fr) => (
              <article
                key={fr.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
              >
                <div>
                  <p className="font-medium text-text">{fr.title}</p>
                  <p className="text-xs text-text-muted">{fr.tenant_name}</p>
                </div>
                <span className="rounded-full bg-surface-2 px-3 py-1 text-xs text-text">
                  {fr.status}
                </span>
              </article>
            ))
          )}
        </section>
      </div>
    </AdminLayout>
  );
}
