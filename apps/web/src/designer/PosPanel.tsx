import { ArrowDown, ArrowUp } from '@phosphor-icons/react';
import type { TenantConfig } from '@riwaq/config-schema';
import { Card, IconButton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { useCatalog } from '../pos/api';
import { PAY_METHODS, orderCategories, posLayout, type CardSize, type PayMethod } from '../pos/layout';
import { moveCategory, setPos } from './ops';

const SIZES: CardSize[] = ['small', 'medium', 'large'];

/** «الكاشير» in the designer (M7.7a, PRD 9.4): card size, payment methods shown, category order.
 * Changes go to the draft like every other designer change (undo, preview, publish). */
export function PosPanel({ config, run }: { config: TenantConfig; run: (change: (cfg: TenantConfig) => TenantConfig) => boolean }) {
  const { t } = useTranslation();
  const layout = posLayout(config);
  const catalog = useCatalog();
  const categories = orderCategories(catalog.data?.categories ?? [], layout.categoryOrder);
  const ids = categories.map((c) => c.id);

  function toggleMethod(m: PayMethod, on: boolean) {
    const next = on ? [...layout.paymentMethods, m] : layout.paymentMethods.filter((x) => x !== m);
    run((c) => setPos(c, { payment_methods: PAY_METHODS.filter((x) => next.includes(x)) as NonNullable<TenantConfig['pos']>['payment_methods'] }));
  }

  return (
    <section aria-labelledby="designer-pos-title">
    <Card className="flex flex-col gap-3">
      <h2 id="designer-pos-title" className="text-lg font-semibold text-text">{t('designer.pos.title')}</h2>
      <div role="radiogroup" aria-label={t('designer.pos.cardSize')} className="flex flex-col gap-2">
        <span className="text-sm text-text-muted">{t('designer.pos.cardSize')}</span>
        <div className="grid grid-cols-3 gap-2">
          {SIZES.map((size) => (
            <button key={size} type="button" role="radio" aria-checked={layout.cardSize === size}
              onClick={() => run((c) => setPos(c, { card_size: size }))}
              className="min-h-11 rounded-button border border-border-input text-base text-text aria-checked:border-primary aria-checked:bg-primary-tint aria-checked:text-primary">
              {t(`designer.pos.sizes.${size}`)}
            </button>
          ))}
        </div>
      </div>
      <fieldset className="flex flex-col gap-1">
        <legend className="text-sm text-text-muted">{t('designer.pos.methods')}</legend>
        {PAY_METHODS.map((m) => (
          <label key={m} className="inline-flex min-h-11 items-center gap-3 text-text">
            <input type="checkbox" className="size-5 accent-primary" checked={layout.paymentMethods.includes(m)}
              onChange={(e) => toggleMethod(m, e.target.checked)} />
            {t(`pos.${m}`)}
          </label>
        ))}
      </fieldset>
      <div className="flex flex-col gap-1">
        <h3 className="text-sm text-text-muted">{t('designer.pos.categoryOrder')}</h3>
        {categories.length === 0 ? (
          <p className="text-sm text-text-muted">{t('designer.pos.noCategories')}</p>
        ) : (
          <ol className="flex flex-col gap-1">
            {categories.map((cat, i) => (
              <li key={cat.id} className="flex items-center gap-1">
                <span className="min-w-0 flex-1 text-text wrap-break-word">{cat.name}</span>
                <IconButton label={t('designer.moveUp', { name: cat.name })} icon={<ArrowUp aria-hidden className="size-4" />} disabled={i === 0}
                  onClick={() => run((c) => moveCategory(c, ids, cat.id, i - 1))} />
                <IconButton label={t('designer.moveDown', { name: cat.name })} icon={<ArrowDown aria-hidden className="size-4" />} disabled={i === categories.length - 1}
                  onClick={() => run((c) => moveCategory(c, ids, cat.id, i + 1))} />
              </li>
            ))}
          </ol>
        )}
      </div>
    </Card>
    </section>
  );
}
