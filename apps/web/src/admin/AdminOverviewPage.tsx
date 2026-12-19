import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

const HEALTH_KEYS = ['database', 'redis', 'storage'] as const;

interface OverviewPayload {
  health: {
    database: string;
    redis: string;
    storage: string;
    zatca: { total_invoices: number; pending_count: number };
  };
  ai_usage: {
    tenant_id: string;
    tenant_name: string;
    plan_key: string;
    daily_calls: number;
    monthly_calls: number;
    daily_quota: number;
    estimated_cost_halalas: number;
  }[];
}

export function AdminOverviewPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [data, setData] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetch('/api/v1/admin/overview', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then(async (r) => (r.ok ? ((await r.json()) as OverviewPayload) : null))
      .then((body) => {
        if (active && body) setData(body);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <AdminLayout>
      <div className="space-y-8">
        <h1 className="font-display text-2xl font-semibold text-text">
          {t('admin.overview.title')}
        </h1>

        {loading || !data ? (
          <div className="h-32 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none" />
        ) : (
          <>
            <section className="space-y-3">
              <h2 className="text-lg font-semibold text-text">
                {t('admin.overview.healthTitle')}
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {HEALTH_KEYS.map((k) => {
                  const ok = data.health[k] === 'operational';
                  return (
                    <div
                      key={k}
                      className="rounded-card border border-border bg-surface p-4"
                    >
                      <p className="text-xs text-text-muted">{t(`admin.overview.${k}`)}</p>
                      <p
                        className={
                          ok
                            ? 'mt-1 text-base font-semibold text-success'
                            : 'mt-1 text-base font-semibold text-warning'
                        }
                      >
                        {ok ? t('admin.overview.operational') : t('admin.overview.degraded')}
                      </p>
                    </div>
                  );
                })}
                <div className="rounded-card border border-border bg-surface p-4">
                  <p className="text-xs text-text-muted">{t('admin.overview.zatcaTotal')}</p>
                  <p className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {data.health.zatca.total_invoices}
                  </p>
                  <p className="mt-0.5 text-xs text-text-muted tabular-nums">
                    {t('admin.overview.zatcaPending')}: {data.health.zatca.pending_count}
                  </p>
                </div>
              </div>
            </section>

            <section className="space-y-3">
              <h2 className="text-lg font-semibold text-text">
                {t('admin.overview.aiTitle')}
              </h2>
              <div className="space-y-2">
                {data.ai_usage.map((u) => (
                  <article
                    key={u.tenant_id}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
                  >
                    <div>
                      <p className="font-medium text-text">{u.tenant_name}</p>
                      <p className="text-xs text-text-muted">{u.plan_key}</p>
                    </div>
                    <div className="flex flex-wrap gap-6 text-sm tabular-nums">
                      <span>
                        {t('admin.overview.dailyCalls')}: {u.daily_calls} / {u.daily_quota}
                      </span>
                      <span>
                        {t('admin.overview.monthlyCalls')}: {u.monthly_calls}
                      </span>
                      <span className="font-semibold text-primary">
                        {t('admin.overview.estimatedCost')}: {u.estimated_cost_halalas}
                      </span>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </AdminLayout>
  );
}
