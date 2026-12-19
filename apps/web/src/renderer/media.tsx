import { Button, FileButton } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api, apiBlob } from '../lib/api';

const ID = /^[0-9a-f-]{36}$/;

/** An uploaded image, read with the session (images are private to the shop). */
export function MediaImage({ id, alt, className }: { id: unknown; alt: string; className?: string }) {
  const ok = typeof id === 'string' && ID.test(id);
  const q = useQuery({ queryKey: ['media', id], enabled: ok, staleTime: Infinity, queryFn: () => apiBlob(`/media/${String(id)}`) });
  const url = useMemo(() => (q.data ? URL.createObjectURL(q.data) : null), [q.data]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  return url ? <img src={url} alt={alt} className={className} /> : null;
}

/** Image field: choose a picture from the device; it is uploaded at once and shown. */
export function ImageInput({ label, value, onChange, error, uploadPath = '/media' }: { label: string; value: unknown; onChange: (v: string | null) => void; error?: string; uploadPath?: string }) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string>();

  async function upload(file: File) {
    setBusy(true);
    setFailed(undefined);
    try {
      const form = new FormData();
      form.append('file', file);
      onChange((await api<{ id: string }>(uploadPath, { method: 'POST', body: form })).id);
    } catch (err) {
      setFailed(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div role="group" aria-label={label} className="flex flex-col gap-2">
      <p aria-hidden className="text-sm font-medium text-text">{label}</p>
      <MediaImage id={value} alt={t('renderer.imageAlt', { label })} className="h-32 w-32 rounded-card border border-border object-cover" />
      <div className="flex flex-wrap gap-2">
        <FileButton label={t(value ? 'renderer.changeImage' : 'renderer.chooseImage')} accept="image/png,image/jpeg,image/webp" disabled={busy} onFile={(f) => void upload(f)} />
        {value ? <Button variant="ghost" onClick={() => onChange(null)}>{t('renderer.removeImage')}</Button> : null}
      </div>
      <p role="status" className="text-sm text-text-muted">{busy ? t('renderer.uploading') : ''}</p>
      {failed ?? error ? <p role="alert" className="text-sm text-danger">{failed ?? error}</p> : null}
    </div>
  );
}
