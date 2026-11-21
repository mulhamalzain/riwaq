import { Button, Card } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useLogoUrl } from '../lib/logo';

/** «الشعار» (M7.7g, PRD 9.4). The logo is a file, not part of the draft: it is saved at once. */
export function LogoPanel({ focus }: { focus?: boolean }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const url = useLogoUrl();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string>();
  const heading = useRef<HTMLHeadingElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (focus) {
      heading.current?.scrollIntoView({ block: 'start' });
      heading.current?.focus();
    }
  }, [focus]);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setMessage(undefined);
    try {
      await action();
      await client.invalidateQueries({ queryKey: ['logo'] });
      setMessage(t(done));
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
      if (input.current) input.current.value = '';
    }
  }

  function upload(file: File | undefined) {
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    void run(() => api('/branding/logo', { method: 'POST', body: form }), 'designer.logo.saved');
  }

  return (
    <section aria-labelledby="designer-logo-title">
      <Card className="flex flex-col gap-3">
        <h2 id="designer-logo-title" ref={heading} tabIndex={-1} className="text-lg font-semibold text-text">{t('designer.logo.title')}</h2>
        <p className="text-sm text-text-muted">{t('designer.logo.note')}</p>
        {url ? (
          <img src={url} alt={t('designer.logo.alt')} className="h-24 w-24 self-start rounded-card border border-border bg-surface object-contain p-2" />
        ) : (
          <p className="text-sm text-text-muted">{t('designer.logo.none')}</p>
        )}
        {/* The browser's own file button shows English text, so it is hidden and an Arabic
            label acts as the button (the input keeps keyboard focus). */}
        <div>
          <input ref={input} id="designer-logo-file" type="file" accept="image/png,image/jpeg,image/webp" disabled={busy}
            className="peer sr-only" onChange={(e) => upload(e.target.files?.[0])} />
          <label htmlFor="designer-logo-file"
            className="inline-flex min-h-11 cursor-pointer items-center rounded-button border border-border-input bg-surface px-4 font-medium text-text hover:bg-surface-2 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--focus)] peer-disabled:cursor-not-allowed peer-disabled:opacity-50">
            {t('designer.logo.choose')}
          </label>
        </div>
        {url ? (
          <Button variant="ghost" loading={busy} onClick={() => void run(() => api('/branding/logo', { method: 'DELETE' }), 'designer.logo.removed')}>
            {t('designer.logo.remove')}
          </Button>
        ) : null}
        <p role="status" aria-live="polite" className="text-sm text-text">{message}</p>
      </Card>
    </section>
  );
}
