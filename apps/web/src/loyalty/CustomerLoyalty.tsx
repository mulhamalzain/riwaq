import { Card, Money } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { formatDate } from '../renderer/format';
import { useCustomerPoints } from './api';

/** M12.1: on the customer's screen: their points. Hidden while the points program is off. */
export function CustomerLoyalty({ customerId }: { customerId: string }) {
  const { t } = useTranslation();
  const points = useCustomerPoints(customerId);
  const data = points.data;
  if (!data || !data.enabled) return null;
  const expiry = data.next_expiry ? formatDate(data.next_expiry) : null;

  return (
    <section aria-label={t('loyalty.customer.title')}>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text">{t('loyalty.customer.title')}</h2>
        <p className="flex flex-wrap items-baseline gap-x-2 text-text">
          <span className="tabular-nums">{t('pos.pointsBalance', { count: data.balance })}</span>
          <span className="text-text-muted">{t('pos.pointsWorth')} <Money halalas={data.value} /></span>
          {expiry ? <span className="text-sm text-text-muted">{t('loyalty.customer.expires', { date: expiry })}</span> : null}
        </p>
      </Card>
    </section>
  );
}
