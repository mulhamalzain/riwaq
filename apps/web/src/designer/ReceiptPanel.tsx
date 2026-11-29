import type { TenantConfig } from '@riwaq/config-schema';
import { Card, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { receiptLayout } from '../pos/layout';
import { setReceipt } from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => boolean;

/** «الإيصال» in the designer (M7.7b, PRD 9.4). Legal fields are always printed and not listed here. */
export function ReceiptPanel({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  const layout = receiptLayout(config);
  const saved = config.receipt?.review_url ?? '';
  const [editing, setEditing] = useState<string | null>(null); // typed text until the field loses focus

  const toggles = [
    ['show_branch', layout.showBranch, 'branch'],
    ['show_cr_number', layout.showCrNumber, 'crNumber'],
    ['show_payments', layout.showPayments, 'payments'],
  ] as const;

  return (
    <section aria-labelledby="designer-receipt-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-receipt-title" className="text-lg font-semibold text-text">{t('designer.receipt.title')}</h2>
        <fieldset className="flex flex-col gap-1">
          <legend className="text-sm text-text-muted">{t('designer.receipt.fields')}</legend>
          {toggles.map(([key, on, label]) => (
            <label key={key} className="inline-flex min-h-11 items-center gap-3 text-text">
              <input type="checkbox" className="size-5 accent-primary" checked={on}
                onChange={(e) => run((c) => setReceipt(c, { [key]: e.target.checked }))} />
              {t(`designer.receipt.${label}`)}
            </label>
          ))}
          <p className="text-sm text-text-muted">{t('designer.receipt.legal')}</p>
        </fieldset>
        <TextField label={t('designer.receipt.footer')} value={config.receipt?.footer ?? ''} maxLength={120}
          onChange={(e) => run((c) => setReceipt(c, { footer: e.target.value }))} />
        <TextField label={t('designer.receipt.reviewUrl')} value={editing ?? saved} maxLength={200} dir="ltr" inputMode="url"
          onChange={(e) => setEditing(e.target.value)}
          onBlur={() => {
            if (editing !== null && editing !== saved) run((c) => setReceipt(c, { review_url: editing }));
            setEditing(null);
          }} />
      </Card>
    </section>
  );
}
