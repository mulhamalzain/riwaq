import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

interface AdminTenantRow {
  id: string;
  name: string;
  business_type: string;
  plan_key: string;
  status: string;
  suspended_reason: string;
  branches_count: number;
}

export function AdminTenantsPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [items, setItems] = useState<AdminTenantRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [suspendTarget, setSuspendTarget] = useState<AdminTenantRow | null>(null);
  const [reason, setReason] = useState('');
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    fetch(`/api/v1/admin/tenants?${params.toString()}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then(async (res) => {
        if (!res.ok) throw new Error('load');
        return (await res.json()) as { items: AdminTenantRow[] };
      })
      .then((body) => {
        if (!active) return;
        setItems(body.items ?? []);
        setError(false);
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [q, statusFilter, token, tick]);

  async function handleSuspend() {
    if (!suspendTarget || !reason.trim()) return;
    const res = await fetch(`/api/v1/admin/tenants/${suspendTarget.id}/suspend`, {
      method: 'POST',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ reason: reason.trim() }),
    });
    if (res.ok) {
      setSuspendTarget(null);
      setReason('');
      setTick((n) => n + 1);
    }
  }

  async function handleReactivate(id: string) {
    const res = await fetch(`/api/v1/admin/tenants/${id}/reactivate`, {
      method: 'POST',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'X-Riwaq-CSRF': '1',
      },
    });
    if (res.ok) setTick((n) => n + 1);
  }

  return (
    <AdminLayout>
      <section className="space-y-6">
        <h1 className="font-display text-2xl font-semibold text-text">
          {t('admin.tenants.title')}
        </h1>

        <div className="flex flex-wrap gap-3">
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={t('admin.tenants.searchPlaceholder')}
            className="min-h-11 flex-1 rounded-input border border-border-input bg-surface px-3 text-sm text-text"
          />
          <select
            aria-label={t('admin.tenants.allStatuses')}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="min-h-11 rounded-input border border-border-input bg-surface px-3 text-sm text-text"
          >
            <option value="">{t('admin.tenants.allStatuses')}</option>
            <option value="active">{t('admin.tenants.active')}</option>
            <option value="suspended">{t('admin.tenants.suspended')}</option>
            <option value="read_only">{t('admin.tenants.readOnly')}</option>
          </select>
        </div>

        {suspendTarget ? (
          <div className="rounded-card border border-warning/40 bg-surface p-5 space-y-3">
            <h2 className="text-base font-semibold text-text">{suspendTarget.name}</h2>
            <label htmlFor="suspend-reason" className="block text-sm font-medium text-text">
              {t('admin.tenants.reasonLabel')}
            </label>
            <input
              id="suspend-reason"
              type="text"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={t('admin.tenants.reasonPlaceholder')}
              className="min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleSuspend()}
                className="min-h-11 rounded-button bg-danger px-4 text-sm font-semibold text-on-primary"
              >
                {t('admin.tenants.confirmSuspend')}
              </button>
              <button
                type="button"
                onClick={() => {
                  setSuspendTarget(null);
                  setReason('');
                }}
                className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm text-text"
              >
                {t('admin.tenants.cancel')}
              </button>
            </div>
          </div>
        ) : null}

        {loading ? (
          <div className="h-32 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none" />
        ) : error ? (
          <p role="alert" className="text-sm text-danger">
            {t('admin.tenants.error')}
          </p>
        ) : items.length === 0 ? (
          <p className="rounded-card border border-border bg-surface p-6 text-sm text-text-muted">
            {t('admin.tenants.empty')}
          </p>
        ) : (
          <div className="space-y-3">
            {items.map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-border bg-surface p-4"
              >
                <div className="space-y-1">
                  <h2 className="text-base font-semibold text-text">{item.name}</h2>
                  <p className="text-xs text-text-muted">
                    {item.business_type} · {item.plan_key} · {t('admin.tenants.branchesCount')}:{' '}
                    <span className="tabular-nums">{item.branches_count}</span>
                  </p>
                  {item.suspended_reason ? (
                    <p className="text-xs text-danger">{item.suspended_reason}</p>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-surface-2 px-3 py-1 text-xs font-medium text-text">
                    {item.status === 'suspended'
                      ? t('admin.tenants.suspended')
                      : item.status === 'read_only'
                        ? t('admin.tenants.readOnly')
                        : t('admin.tenants.active')}
                  </span>
                  {item.status === 'suspended' ? (
                    <button
                      type="button"
                      onClick={() => void handleReactivate(item.id)}
                      className="min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary"
                    >
                      {t('admin.tenants.reactivate')}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setSuspendTarget(item)}
                      className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-danger"
                    >
                      {t('admin.tenants.suspend')}
                    </button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </AdminLayout>
  );
}
