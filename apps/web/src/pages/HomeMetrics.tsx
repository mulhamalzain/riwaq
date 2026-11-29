import { Card, Money } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';

/** Home metrics from GET /reports/home (M7.7d): real numbers only, in the owner's order. */
export type HomeMetric =
  | { key: 'sales_today'; label: string; net_sales: number; orders_count: number }
  | { key: 'compare_yesterday'; difference: number; first: { net_sales: number }; second: { net_sales: number } }
  | { key: 'top_products'; items: { name: string; qty_milli: number; gross: number }[] }
  | { key: 'low_stock'; items: { name: string; qty_milli: number }[] };

// Isolated left-to-right so a negative stock reads «-1», not «1-», inside Arabic text.
const qty = (milli: number) => `⁦${milli / 1000}⁩`;

function Body({ metric }: { metric: HomeMetric }) {
  const { t } = useTranslation();
  switch (metric.key) {
    case 'sales_today':
      return (
        <div className="flex flex-col gap-1">
          <Money halalas={metric.net_sales} className="font-display text-3xl text-text" />
          <p className="text-text-muted">{t('home.metrics.orders', { count: metric.orders_count })}</p>
        </div>
      );
    case 'compare_yesterday': {
      const d = metric.difference;
      if (d === 0) return <p className="text-text">{t('home.metrics.same')}</p>;
      return (
        <p className="text-text">
          {t(d > 0 ? 'home.metrics.more' : 'home.metrics.less')} <Money halalas={Math.abs(d)} />
        </p>
      );
    }
    case 'top_products':
    case 'low_stock': {
      const title = t(`home.metrics.titles.${metric.key}`);
      if (metric.items.length === 0) return <p className="text-text-muted">{t(`home.metrics.none.${metric.key}`)}</p>;
      return (
        <ol aria-label={title} className="flex flex-col gap-1">
          {metric.items.map((item) => (
            <li key={item.name} className="flex justify-between gap-3 text-text">
              <span className="wrap-break-word">{item.name}</span>
              <span className="tabular text-text-muted">{t('home.metrics.qty', { qty: qty(item.qty_milli) })}</span>
            </li>
          ))}
        </ol>
      );
    }
  }
}

export function HomeMetrics({ metrics }: { metrics: HomeMetric[] }) {
  const { t } = useTranslation();
  return (
    <section aria-label={t('home.metrics.region')}>
    <Card className="flex flex-col divide-y divide-border">
      {metrics.map((m) => (
        <section key={m.key} aria-labelledby={`home-${m.key}`} className="flex flex-col gap-2 py-4 first:pt-0 last:pb-0">
          <h2 id={`home-${m.key}`} className="text-base font-semibold text-text">{t(`home.metrics.titles.${m.key}`)}</h2>
          <Body metric={m} />
        </section>
      ))}
    </Card>
    </section>
  );
}
