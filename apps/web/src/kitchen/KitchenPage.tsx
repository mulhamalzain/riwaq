import { Button, Card, EmptyState, ReceiptIllustration, Skeleton } from '@riwaq/ui';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useLiveRefresh } from '../lib/liveRefresh';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { formatKilos } from '../pos/weigh';
import type { Ticket } from '../tables/api';

const REFRESH_MS = 15_000; // safety net if the live stream drops
const STEPS = ['start', 'ready', 'served'] as const;

function minutesAgo(iso: string, now: number): number {
  return Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60_000));
}

/** M10.2 (PRD 13.8): what the tables sent, oldest first, with one step at a time. */
export function KitchenPage() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const board = useQuery({
    queryKey: ['kitchen'],
    queryFn: () => api<{ items: (Ticket & { created_at: string })[] }>('/kitchen'),
    refetchInterval: REFRESH_MS,
  });
  useLiveRefresh('/kitchen/stream', ['kitchen']);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(id);
  }, []);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');

  async function step(ticket: Ticket, name: 'start' | 'ready' | 'served') {
    setBusy(ticket.id);
    setError('');
    try {
      await api(`/kitchen/tickets/${ticket.id}/${name}`, { method: 'POST' });
      await client.invalidateQueries({ queryKey: ['kitchen'] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(null);
    }
  }

  return (
    <main className="flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('kitchen.title')}</h1>
        {/* M10.3: the customers' screen opens in its own tab (often a TV in the shop). */}
        <Link to="/order-status" target="_blank" className="inline-flex min-h-11 items-center text-primary underline">{t('kitchen.statusScreen')}</Link>
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {board.isPending ? (
        <div aria-busy="true" className="grid gap-3 md:grid-cols-3"><Skeleton className="h-40" /><Skeleton className="h-40" /></div>
      ) : board.isError ? (
        <p role="status" className="text-text">{board.error.message}</p>
      ) : board.data.items.length === 0 ? (
        <Card><EmptyState illustration={<ReceiptIllustration />} text={t('kitchen.empty')} /></Card>
      ) : (
        <ul aria-live="polite" className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {board.data.items.map((ticket) => {
            const waiting = ticket.items.some((i) => i.kitchen_status === 'new');
            const cooking = ticket.items.some((i) => i.kitchen_status === 'new' || i.kitchen_status === 'preparing');
            const next = STEPS[waiting ? 0 : cooking ? 1 : 2];
            return (
              <li key={ticket.id}>
                <Card className={`flex flex-col gap-3 ${cooking ? '' : 'border-success'}`}>
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h2 className="text-lg font-semibold text-text wrap-break-word">
                      {t('kitchen.ticket', { number: ticket.number, table: ticket.table_name ?? t('kitchen.takeaway') })}
                    </h2>
                    <span className="text-sm text-text-muted">{t('kitchen.minutes', { count: minutesAgo(ticket.created_at, now) })}</span>
                  </div>
                  <ul className="flex flex-col gap-2">
                    {ticket.items.map((item) => (
                      <li key={item.id} className="flex flex-wrap items-baseline justify-between gap-2 text-text">
                        <span className="flex flex-col">
                          <span className="text-lg wrap-break-word">
                            {t('kitchen.line', { qty: item.qty_milli % 1000 ? t('pos.kilos', { kg: formatKilos(item.qty_milli) }) : item.qty_milli / 1000, name: item.name })}
                          </span>
                          {item.note ? <span className="text-sm font-medium text-warning wrap-break-word">{item.note}</span> : null}
                        </span>
                        <span className="text-sm text-text-muted">{t(`kitchen.status.${item.kitchen_status}`)}</span>
                      </li>
                    ))}
                  </ul>
                  <Button size="lg" loading={busy === ticket.id} variant={next === 'served' ? 'secondary' : 'primary'}
                    onClick={() => void step(ticket, next)}>
                    {t(`kitchen.step.${next}`)}
                  </Button>
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
