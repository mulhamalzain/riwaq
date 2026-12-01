import { ArrowDown, ArrowUp } from '@phosphor-icons/react';
import type { TenantConfig } from '@riwaq/config-schema';
import { Card, IconButton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { HOME_METRICS, moveMetric, toggleMetric, type HomeMetricKey } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => boolean;

/** «الرئيسية» in the designer (M7.7d, PRD 9.4): which metrics show and in what order. */
export function HomePanel({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  // Services have no stock, so a shop of services is not offered the stock metric.
  const service = useSession((s) => s.me?.profile.kind === 'service');
  const fits = (k: HomeMetricKey) => !(service && k === 'low_stock');
  const shown = ((config.home?.metrics?.length ? config.home.metrics : HOME_METRICS) as HomeMetricKey[]).filter(fits);
  const hidden = HOME_METRICS.filter((k) => !shown.includes(k) && fits(k));
  return (
    <section aria-labelledby="designer-home-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-home-title" className="text-lg font-semibold text-text">{t('designer.home.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.home.note')}</p>
        <ol className="flex flex-col gap-1">
          {shown.map((key, i) => {
            const name = t(`home.metrics.titles.${key}`);
            return (
              <li key={key} className="flex items-center gap-1">
                <label className="inline-flex min-h-11 flex-1 items-center gap-3 text-text">
                  <input type="checkbox" className="size-5 accent-primary" checked
                    disabled={shown.length === 1} onChange={() => run((c) => toggleMetric(c, key, false))} />
                  {name}
                </label>
                <IconButton label={t('designer.moveUp', { name })} icon={<ArrowUp aria-hidden className="size-4" />} disabled={i === 0}
                  onClick={() => run((c) => moveMetric(c, key, i - 1))} />
                <IconButton label={t('designer.moveDown', { name })} icon={<ArrowDown aria-hidden className="size-4" />} disabled={i === shown.length - 1}
                  onClick={() => run((c) => moveMetric(c, key, i + 1))} />
              </li>
            );
          })}
          {hidden.map((key) => (
            <li key={key}>
              <label className="inline-flex min-h-11 items-center gap-3 text-text-muted">
                <input type="checkbox" className="size-5 accent-primary" checked={false} onChange={() => run((c) => toggleMetric(c, key, true))} />
                {t(`home.metrics.titles.${key}`)}
              </label>
            </li>
          ))}
        </ol>
      </Card>
    </section>
  );
}
