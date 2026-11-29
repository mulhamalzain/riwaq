import { Button, Card, FileButton } from '@riwaq/ui';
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
    }
  }

  function upload(file: File) {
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
        <FileButton label={t('designer.logo.choose')} accept="image/png,image/jpeg,image/webp" disabled={busy} onFile={upload} />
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
