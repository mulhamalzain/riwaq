import { Card, EmptyState, ShelfIllustration, Skeleton } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { api } from '../lib/api';
import { formatQty } from './qty';

interface ReorderItem {
  product_id: string;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  avg_daily_milli: number;
  suggested_milli: number;
}

interface ReorderGroup {
  supplier_id: string | null;
  supplier: string | null;
  phone: string | null;
  whatsapp_url: string | null;
  items: ReorderItem[];
}

const COVER = [7, 14, 30] as const;

/** M11.8 (PRD 13.5): what to order again, from the average sale, grouped by supplier. */
export function ReorderPage() {
  const { t } = useTranslation();
  const [cover, setCover] = useState<number>(7);
  const reorder = useQuery({
    queryKey: ['stock', 'reorder', cover],
    queryFn: () => api<{ groups: ReorderGroup[] }>(`/stock/reorder?days=14&cover=${cover}`),
  });
  const groups = reorder.data?.groups ?? [];

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/stock" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('stock.count.back')}</Link>
      <h1 className="text-2xl text-text">{t('reorder.title')}</h1>
      <p className="text-sm text-text-muted">{t('reorder.hint')}</p>
      <label className="flex max-w-xs flex-col gap-1 text-sm text-text">
        {t('reorder.cover')}
        <select value={cover} onChange={(e) => setCover(Number(e.target.value))}
          className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
          {COVER.map((c) => <option key={c} value={c}>{t('reorder.days', { count: c })}</option>)}
        </select>
      </label>
      {reorder.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
      ) : reorder.isError ? (
        <p role="status" className="text-text">{reorder.error.message}</p>
      ) : groups.length === 0 ? (
        <Card><EmptyState illustration={<ShelfIllustration />} text={t('reorder.empty')} /></Card>
      ) : (
        groups.map((g) => {
          const title = g.supplier ?? t('reorder.noSupplier');
          return (
            <section key={g.supplier_id ?? 'none'} aria-label={title}>
              <Card className="flex flex-col gap-3">
                <h2 className="text-lg font-semibold text-text wrap-break-word">{title}</h2>
                <ul className="flex flex-col divide-y divide-border">
                  {g.items.map((i) => (
                    <li key={i.product_id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
                      <span className="font-medium text-text wrap-break-word">{i.name}</span>
                      <span className="flex flex-wrap gap-x-4 text-sm tabular-nums">
                        <span className="text-text-muted">{t('reorder.have', { qty: formatQty(i.qty_milli, i.by_weight) })}</span>
                        <span className="text-text-muted">{t('reorder.perDay', { qty: formatQty(i.avg_daily_milli, true).replace(/\.?0+$/, '') })}</span>
                        <span className="font-semibold text-text">{t('reorder.suggested', { qty: formatQty(i.suggested_milli, i.by_weight) })}</span>
                      </span>
                    </li>
                  ))}
                </ul>
                {g.whatsapp_url ? (
                  <a href={g.whatsapp_url} target="_blank" rel="noopener noreferrer"
                    className="inline-flex min-h-11 items-center self-start rounded-button bg-primary px-4 font-medium text-on-primary">
                    {t('reorder.whatsapp')}
                  </a>
                ) : (
                  <p className="text-sm text-text-muted">{t(g.supplier_id ? 'reorder.noPhone' : 'reorder.pickSupplier')}</p>
                )}
              </Card>
            </section>
          );
        })
      )}
    </main>
  );
}
