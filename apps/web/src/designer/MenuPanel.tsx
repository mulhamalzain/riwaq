import { ArrowDown, ArrowUp } from '@phosphor-icons/react';
import type { TenantConfig } from '@riwaq/config-schema';
import tokens from '../../../../packages/brand/tokens.json';
import { Card, IconButton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { brandForWhiteText, contrastRatio } from '../lib/contrast';
import { useCatalog } from '../pos/api';
import { orderCategories } from '../pos/layout';
import { moveMenuSection, setStorefront } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => void;

/** Menu text on the brand colour is white in both themes (the contrast check assumes it). */
const ON_BRAND = tokens.light['on-primary'];

/** «المنيو العام» in the designer (M7.7c, PRD 9.4): brand colour with contrast check, section
 * order. Saved now; the public menu (M13) uses them. */
export function MenuPanel({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  const chosen = config.storefront?.brand_color ?? tokens.light.primary;
  const shown = brandForWhiteText(chosen);
  const ratio = contrastRatio(shown.color, ON_BRAND).toFixed(1);
  const catalog = useCatalog();
  const sections = orderCategories(catalog.data?.categories ?? [], config.storefront?.section_order ?? []);
  const ids = sections.map((c) => c.id);

  return (
    <section aria-labelledby="designer-menu-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-menu-title" className="text-lg font-semibold text-text">{t('designer.menu.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.menu.note')}</p>
        <label className="inline-flex min-h-11 items-center gap-3 text-text">
          <input type="color" className="h-11 w-14 cursor-pointer rounded-field border border-border-input bg-surface"
            value={chosen.toLowerCase()} onChange={(e) => run((c) => setStorefront(c, { brand_color: e.target.value }))} />
          {t('designer.menu.color')}
          <span className="tabular text-sm text-text-muted" dir="ltr">{chosen}</span>
        </label>
        <div aria-label={t('designer.menu.preview')} role="img"
          className="flex items-center justify-between rounded-card p-3" style={{ backgroundColor: shown.color, color: ON_BRAND }}>
          <span className="font-semibold">{t('designer.menu.sample')}</span>
          <span className="rounded-button border px-3 py-1 text-sm" style={{ borderColor: ON_BRAND }}>{t('designer.menu.sampleButton')}</span>
        </div>
        <p role="status" className="text-sm text-text-muted">
          {shown.corrected ? t('designer.menu.corrected', { color: `⁦${shown.color}⁩`, ratio }) : t('designer.menu.readable', { ratio })}
        </p>
        <div className="flex flex-col gap-1">
          <h3 className="text-sm text-text-muted">{t('designer.menu.sections')}</h3>
          {sections.length === 0 ? (
            <p className="text-sm text-text-muted">{t('designer.pos.noCategories')}</p>
          ) : (
            <ol className="flex flex-col gap-1">
              {sections.map((cat, i) => (
                <li key={cat.id} className="flex items-center gap-1">
                  <span className="flex-1 truncate text-text">{cat.name}</span>
                  <IconButton label={t('designer.moveUp', { name: cat.name })} icon={<ArrowUp aria-hidden className="size-4" />} disabled={i === 0}
                    onClick={() => run((c) => moveMenuSection(c, ids, cat.id, i - 1))} />
                  <IconButton label={t('designer.moveDown', { name: cat.name })} icon={<ArrowDown aria-hidden className="size-4" />} disabled={i === sections.length - 1}
                    onClick={() => run((c) => moveMenuSection(c, ids, cat.id, i + 1))} />
                </li>
              ))}
            </ol>
          )}
        </div>
      </Card>
    </section>
  );
}
