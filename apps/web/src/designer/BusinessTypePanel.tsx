import { Button, Card } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { loadMe } from '../lib/tenant';
import { BusinessTypePicker } from '../pages/auth/BusinessTypePicker';

const MODES = ['merge', 'replace'] as const;
type Mode = (typeof MODES)[number];

/** M9.7 (PRD 11.4): «تغيير نوع النشاط» -> preview the difference -> «دمج» or «استبدال». */
export function BusinessTypePanel({ onChanged }: { onChanged: () => Promise<unknown> }) {
  const { t } = useTranslation();
  const [type, setType] = useState('');
  const [mode, setMode] = useState<Mode>('merge');
  const [changes, setChanges] = useState<string[] | null>(null);
  const [error, setError] = useState<string>();
  const [done, setDone] = useState('');
  const [busy, setBusy] = useState(false);

  async function call(path: string) {
    setBusy(true);
    setError(undefined);
    try {
      return await api<{ changes?: string[] }>(path, { method: 'POST', body: { business_type: type, mode } });
    } catch (err) {
      setError(err instanceof ApiError ? (err.fields.business_type ?? err.message) : t('errors.unexpected'));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function preview() {
    setDone('');
    if (!type) {
      setError(t('errors.required'));
      return;
    }
    const res = await call('/config/business-type/preview');
    if (res) setChanges(res.changes ?? []);
  }

  async function apply() {
    if (!(await call('/config/business-type'))) return;
    setChanges(null);
    setType('');
    await Promise.all([loadMe(), onChanged()]);
    setDone(t('designer.changeType.done'));
  }

  const pick = (next: () => void) => () => { next(); setChanges(null); setDone(''); };

  return (
    <section aria-label={t('designer.changeType.title')}>
      <Card className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <h2 className="text-lg font-semibold text-text">{t('designer.changeType.title')}</h2>
          <p className="text-sm text-text-muted">{t('designer.changeType.intro')}</p>
        </div>
        <BusinessTypePicker value={type} onChange={(k) => pick(() => setType(k))()} error={error} />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-sm font-medium text-text">{t('designer.changeType.how')}</legend>
          {MODES.map((m) => (
            <label key={m} className="flex min-h-11 items-start gap-3 text-text">
              <input type="radio" name="change-mode" className="mt-1 size-5 accent-primary" checked={mode === m} onChange={pick(() => setMode(m))} />
              <span className="flex flex-col">
                <span className="font-medium">{t(`designer.changeType.${m}`)}</span>
                <span className="text-sm text-text-muted">{t(`designer.changeType.${m}Hint`)}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <p className="text-sm text-text">{t('designer.changeType.safe')}</p>
        {changes ? (
          <div className="flex flex-col gap-2">
            <h3 className="font-medium text-text">{t('designer.changeType.diff')}</h3>
            {changes.length ? (
              <ul aria-label={t('designer.changeType.diff')} className="flex list-disc flex-col gap-1 ps-5 text-sm text-text">
                {changes.map((c) => <li key={c} className="wrap-break-word">{c}</li>)}
              </ul>
            ) : <p className="text-sm text-text-muted">{t('designer.changeType.noDiff')}</p>}
            <Button loading={busy} onClick={() => void apply()}>{t('designer.changeType.apply')}</Button>
          </div>
        ) : (
          <Button variant="secondary" loading={busy} onClick={() => void preview()}>{t('designer.changeType.preview')}</Button>
        )}
        <p role="status" className={done ? 'text-sm text-success' : 'sr-only'}>{done}</p>
      </Card>
    </section>
  );
}
