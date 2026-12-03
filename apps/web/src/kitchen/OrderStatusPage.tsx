import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { useLiveRefresh } from '../lib/liveRefresh';
import { useSession } from '../lib/session';

const KEY = ['order-status'] as const;
const COLUMNS = ['preparing', 'ready'] as const;

/** M10.3 (PRD 13.8): a screen in the shop for customers: order numbers only, large, live. */
export function OrderStatusPage() {
  const { t } = useTranslation();
  const shop = useSession((s) => s.me?.tenant.name ?? '');
  const status = useQuery({
    queryKey: KEY,
    queryFn: () => api<{ preparing: number[]; ready: number[] }>('/orders/status'),
    refetchInterval: 15_000,
  });
  useLiveRefresh('/orders/status/stream', KEY);
  const column = (name: 'preparing' | 'ready') => (
    <section aria-label={t(`orderStatus.${name}`)}
      className={`flex flex-col gap-4 rounded-card border p-6 ${name === 'ready' ? 'border-success bg-surface' : 'border-border bg-surface'}`}>
      <h2 className={`font-display text-3xl ${name === 'ready' ? 'text-success' : 'text-text'}`}>{t(`orderStatus.${name}`)}</h2>
      <ul aria-live="polite" className="flex flex-wrap gap-4">
        {(status.data?.[name] ?? []).map((n) => (
          <li key={n} className="tabular min-w-20 rounded-card bg-surface-2 px-4 py-3 text-center font-display text-4xl text-text">{n}</li>
        ))}
      </ul>
    </section>
  );
  return (
    <main className="flex min-h-dvh flex-col gap-6 bg-bg p-6">
      <h1 className="text-2xl text-text wrap-break-word">{t('orderStatus.title', { shop })}</h1>
      {status.isError ? <p role="status" className="text-text">{status.error.message}</p> : null}
      <div className="grid flex-1 gap-6 md:grid-cols-2">
        {COLUMNS.map((name) => <div key={name} className="contents">{column(name)}</div>)}
      </div>
    </main>
  );
}
