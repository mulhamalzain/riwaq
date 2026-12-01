import { Button, Dialog, Money } from '@riwaq/ui';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { formatDateTime } from '../renderer/format';
import { db, sendAgain, type QueuedSale } from './outbox';

const paid = (sale: QueuedSale) =>
  ((sale.body.payments ?? []) as { amount: number }[]).reduce((sum, p) => sum + p.amount, 0);

/**
 * Sales made offline that the server refused, e.g. a product deleted meanwhile (PRD 15.1).
 * Their money was taken, so they are never deleted here: the reason is shown and they can be
 * sent again once it is solved.
 */
export function ReviewDialog({ tenantId, count, onRetry }: { tenantId: string; count: number; onRetry: () => Promise<void> }) {
  const { t } = useTranslation();
  const [sales, setSales] = useState<QueuedSale[]>([]);
  useEffect(() => {
    let live = true;
    void db.outbox.where('[tenantId+status]').equals([tenantId, 'review']).sortBy('createdAt').then((rows) => {
      if (live) setSales(rows);
    });
    return () => { live = false; };
  }, [tenantId, count]);

  return (
    <Dialog
      trigger={<Button variant="secondary">{t('offline.review', { count })}</Button>}
      title={t('offline.reviewTitle')}
      description={t('offline.reviewHint')}
      confirmLabel={t('offline.sendAgain')}
      cancelLabel={t('offline.close')}
      onConfirm={async () => {
        await sendAgain(tenantId);
        await onRetry();
      }}
    >
      <ul className="flex flex-col divide-y divide-border">
        {sales.map((sale) => (
          <li key={sale.key} className="flex flex-col gap-1 py-3 text-text">
            <span className="flex flex-wrap justify-between gap-2">
              <span>{formatDateTime(String(sale.body.occurred_at ?? sale.createdAt))}</span>
              <Money halalas={paid(sale)} />
            </span>
            {sale.error ? <span className="text-sm text-danger">{sale.error}</span> : null}
          </li>
        ))}
      </ul>
    </Dialog>
  );
}
