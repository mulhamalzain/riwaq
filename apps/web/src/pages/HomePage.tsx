import { Card, EmptyState, ReceiptIllustration, Skeleton } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { api } from '../lib/api';
import { useSession } from '../lib/session';
import { AppShell } from '../renderer/AppShell';
import { HomeMetrics, type HomeMetric } from './HomeMetrics';
import { ZatcaCard } from './ZatcaCard';

const SALES_METRICS = new Set<HomeMetric['key']>(['sales_today', 'compare_yesterday', 'top_products']);

/** No sale today yet: the sales metrics have nothing to say, so the first-sale empty state shows instead. */
function noSalesYet(metrics: HomeMetric[]): boolean {
  const sales = metrics.find((m) => m.key === 'sales_today');
  const top = metrics.find((m) => m.key === 'top_products');
  if (sales) return sales.orders_count === 0;
  return top ? top.items.length === 0 : false;
}

/** Home: the metrics the owner chose in the designer (M7.7d), real numbers only. */
export function HomePage() {
  const { t } = useTranslation();
  const me = useSession((s) => s.me);
  const canSell = useSession((s) => s.me?.permissions.includes('pos.sell') ?? false);
  const navigate = useNavigate();
  const openPos = () => navigate('/pos');
  const home = useQuery({ queryKey: ['home-metrics'], queryFn: () => api<{ metrics: HomeMetric[] }>('/reports/home'), enabled: !!me });
  if (!me) return null;
  const metrics = home.data?.metrics ?? [];
  return (
    <AppShell>
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl text-text">{t('home.welcome', { name: me.tenant.name })}</h1>
          <p className="text-text-muted">{t('home.role', { role: me.role.name })}</p>
        </div>
        <ZatcaCard />
        {home.isPending ? (
          <Card className="flex flex-col gap-3"><Skeleton className="h-6 w-40" /><Skeleton className="h-10 w-56" /></Card>
        ) : home.isError ? (
          <p role="status" className="text-text">{t('home.metrics.error')}</p>
        ) : noSalesYet(metrics) ? (
          <>
            <Card><EmptyState illustration={<ReceiptIllustration />} text={t('home.empty')} {...(canSell ? { actionLabel: t('home.openPos'), onAction: openPos } : {})} /></Card>
            {metrics.some((m) => !SALES_METRICS.has(m.key)) ? <HomeMetrics metrics={metrics.filter((m) => !SALES_METRICS.has(m.key))} /> : null}
          </>
        ) : metrics.length > 0 ? (
          <HomeMetrics metrics={metrics} />
        ) : null}
      </main>
    </AppShell>
  );
}
