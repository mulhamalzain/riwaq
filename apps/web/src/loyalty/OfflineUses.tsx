import { Card, Money } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { formatDateTime } from '../renderer/format';

/** M12.9: a promotion applied to a sale made without the internet (for the owner to check). */
export interface OfflineUse {
  promotion: string;
  discount: number;
  sold_at: string;
  synced_at: string;
  cashier: string;
}

export function OfflineUsesList({ items }: { items: OfflineUse[] }) {
  const { t } = useTranslation();
  if (items.length === 0) return <p className="text-text">{t('promotions.offlineEmpty')}</p>;
  return (
    <ul aria-label={t('promotions.offlineTitle')} className="flex flex-col gap-2">
      {items.map((u) => (
        <li key={`${u.sold_at}-${u.synced_at}-${u.promotion}-${u.discount}`}
          className="flex flex-col gap-1 border-t border-border pt-2 text-sm text-text-muted">
          <span className="flex flex-wrap items-baseline gap-x-2 text-base text-text">
            <span className="wrap-break-word">{u.promotion}</span>
            <span>{t('promotions.offlineOff')}</span><Money halalas={u.discount} />
          </span>
          <span className="flex flex-wrap gap-x-3">
            <span>{t('promotions.offlineSold', { at: formatDateTime(u.sold_at) })}</span>
            <span>{t('promotions.offlineSynced', { at: formatDateTime(u.synced_at) })}</span>
            {u.cashier ? <span className="wrap-break-word">{t('promotions.offlineCashier', { name: u.cashier })}</span> : null}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** «عروض على مبيعات بلا اتصال»: on «الولاء», under the promotions. */
export function OfflineUses() {
  const { t } = useTranslation();
  const uses = useQuery({
    queryKey: ['promotions', 'offline-uses'],
    queryFn: () => api<{ items: OfflineUse[] }>('/promotions/offline-uses'),
  });
  return (
    <Card className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold text-text">{t('promotions.offlineTitle')}</h2>
      <p className="text-sm text-text-muted">{t('promotions.offlineHint')}</p>
      {uses.isError ? <p role="status" className="text-text">{uses.error.message}</p> : null}
      {uses.data ? <OfflineUsesList items={uses.data.items} /> : null}
    </Card>
  );
}
