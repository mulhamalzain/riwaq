import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { MarketingLayout } from './MarketingLayout';

interface StatusComponent {
  key: string;
  label: string;
  status: 'operational' | 'degraded';
}

interface StatusPayload {
  overall: 'operational' | 'degraded';
  checked_at: string;
  components: StatusComponent[];
}

export function StatusPage() {
  const { t } = useTranslation();
  const [data, setData] = useState<StatusPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    fetch('/api/v1/public/status')
      .then(async (res) => {
        if (!res.ok) throw new Error('status');
        return (await res.json()) as StatusPayload;
      })
      .then((body) => {
        if (!active) return;
        setData(body);
        setError(false);
      })
      .catch(() => {
        if (!active) return;
        setError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tick]);

  function handleRefresh() {
    setLoading(true);
    setError(false);
    setTick((n) => n + 1);
  }

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-3xl px-4 py-12">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="font-display text-3xl font-semibold text-text">
              {t('platformStatus.title')}
            </h1>
            <p className="mt-2 text-base text-text-muted">{t('platformStatus.subtitle')}</p>
          </div>
          <button
            type="button"
            onClick={handleRefresh}
            className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text hover:bg-surface-2"
          >
            {t('platformStatus.refresh')}
          </button>
        </div>

        {loading ? (
          <div className="mt-8 space-y-3" aria-busy="true">
            <p className="text-sm text-text-muted">{t('platformStatus.loading')}</p>
            <div className="h-16 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none" />
            <div className="h-16 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none" />
          </div>
        ) : error || !data ? (
          <div role="alert" className="mt-8 rounded-card border border-danger/40 bg-surface p-6">
            <p className="text-sm text-danger">{t('platformStatus.error')}</p>
          </div>
        ) : (
          <div className="mt-8 space-y-6">
            <div
              role="status"
              aria-live="polite"
              className={
                data.overall === 'operational'
                  ? 'rounded-card border border-success/40 bg-surface p-6'
                  : 'rounded-card border border-warning/40 bg-surface p-6'
              }
            >
              <p
                className={
                  data.overall === 'operational'
                    ? 'text-lg font-semibold text-success'
                    : 'text-lg font-semibold text-warning'
                }
              >
                {data.overall === 'operational'
                  ? t('platformStatus.overallOk')
                  : t('platformStatus.overallDegraded')}
              </p>
              <p className="mt-1 text-xs text-text-muted tabular-nums">
                {t('platformStatus.checkedAt', { time: data.checked_at })}
              </p>
            </div>

            <ul className="space-y-3">
              {data.components.map((comp) => (
                <li
                  key={comp.key}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
                >
                  <span className="text-base font-medium text-text">{comp.label}</span>
                  <span
                    className={
                      comp.status === 'operational'
                        ? 'rounded-full bg-primary-tint px-3 py-1 text-xs font-semibold text-success'
                        : 'rounded-full bg-surface-2 px-3 py-1 text-xs font-semibold text-warning'
                    }
                  >
                    {comp.status === 'operational'
                      ? t('platformStatus.operational')
                      : t('platformStatus.degraded')}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </MarketingLayout>
  );
}
