import { CalendarBlank, CashRegister, Hourglass, Notebook, Package, Repeat, Scales, Truck, type Icon } from '@phosphor-icons/react';
import { Card } from '@riwaq/ui';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';

/** M9.6 (PRD 11.3): what «نشاط آخر» can ask for. Built parts only; the server checks the same list. */
export const NEEDS = ['pos', 'inventory', 'appointments', 'delivery', 'subscriptions', 'credit', 'weighing', 'expiry'] as const;
export type Need = (typeof NEEDS)[number];
export const DEFAULT_NEEDS: Need[] = ['pos', 'inventory'];

const ICONS: Record<Need, Icon> = {
  pos: CashRegister, inventory: Package, appointments: CalendarBlank, delivery: Truck,
  subscriptions: Repeat, credit: Notebook, weighing: Scales, expiry: Hourglass,
};

export interface Preview {
  screens: { id: string; title: string; summary: string }[];
  modules: string[];
  payment_methods: string[];
}

/** «صف نشاطك» and «اختر ما تحتاجه» (multi choice with icons). */
export function NeedsPicker({ description, onDescription, needs, onNeeds }: {
  description: string;
  onDescription: (v: string) => void;
  needs: Need[];
  onNeeds: (v: Need[]) => void;
}) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <label htmlFor={id} className="text-base font-medium text-text">{t('other.describe')}</label>
        <textarea id={id} rows={3} maxLength={300} value={description} placeholder={t('other.describeExample')}
          onChange={(e) => onDescription(e.target.value)}
          className="min-h-11 w-full rounded-field border border-border-input bg-surface px-3 py-2 text-base text-text" />
      </div>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-base font-medium text-text">{t('other.needs')}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {NEEDS.map((n) => {
            const NeedIcon = ICONS[n];
            const on = needs.includes(n);
            return (
              <label key={n} className="flex min-h-14 items-center gap-3 rounded-button border border-border-input bg-surface px-3 text-text has-[:checked]:border-primary has-[:checked]:bg-primary-tint">
                <input type="checkbox" className="size-5 accent-primary" checked={on}
                  onChange={(e) => onNeeds(e.target.checked ? NEEDS.filter((x) => x === n || needs.includes(x)) : needs.filter((x) => x !== n))} />
                <NeedIcon aria-hidden className="size-5 shrink-0 text-primary" />
                <span className="wrap-break-word">{t(`other.need.${n}`)}</span>
              </label>
            );
          })}
        </div>
      </fieldset>
    </div>
  );
}

/** «جهّزنا لك نظامًا مقترحًا. راجعه قبل البدء.» */
export function ProposedSystem({ preview }: { preview: Preview }) {
  const { t } = useTranslation();
  const has = (m: string) => preview.modules.includes(m);
  return (
    <section aria-label={t('other.plan')} className="flex flex-col gap-3">
      <Card className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-text">{t('other.planBasics')}</h2>
        <ul className="flex list-disc flex-col gap-1 ps-5 text-text">
          <li>{t('other.need.pos')}: {t(has('pos') ? 'other.on' : 'other.off')}</li>
          <li>{t('other.need.inventory')}: {t(has('inventory') ? 'other.on' : 'other.off')}</li>
          <li>{t('other.methods', { list: preview.payment_methods.map((m) => t(`pos.${m}`)).join('، ') })}</li>
        </ul>
      </Card>
      <Card className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-text">{t('other.planScreens')}</h2>
        {preview.screens.length === 0 ? (
          <p className="text-text-muted">{t('other.noScreens')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {preview.screens.map((s) => (
              <li key={s.id} className="flex flex-col">
                <span className="font-medium text-text wrap-break-word">{s.title}</span>
                <span className="text-sm text-text-muted wrap-break-word">{s.summary}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </section>
  );
}
