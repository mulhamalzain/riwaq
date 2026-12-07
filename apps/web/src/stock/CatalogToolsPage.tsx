import { Button, Card, FileButton, Skeleton, TextField } from '@riwaq/ui';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api, apiBlob } from '../lib/api';

interface Product { id: string; name: string; kind: string }
interface Category { id: string; name: string }
interface Preview { applied: boolean; create: number; update: number; errors: string[] }

const TABS = ['bulk', 'files'] as const;
const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';
const KEEP = '';
const XLSX_EXT = '.xlsx'; // a file extension, not text for people
const NONE = 'none';

function BulkEdit() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const catalog = useQuery({ queryKey: ['catalog'], queryFn: () => api<{ products: Product[]; categories: Category[] }>('/catalog') });
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [percent, setPercent] = useState('');
  const [category, setCategory] = useState(KEEP);
  const [tax, setTax] = useState(KEEP);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const products = (catalog.data?.products ?? []).filter((p) => p.kind !== 'service');

  async function apply() {
    setNotice('');
    const pct = percent.trim() === '' ? null : Number(percent);
    if (chosen.size === 0) { setError(t('tools.pickProducts')); return; }
    if (pct !== null && (!Number.isInteger(pct) || pct < -90 || pct > 500)) { setError(t('tools.percentError')); return; }
    if (pct === null && category === KEEP && tax === KEEP) { setError(t('tools.nothing')); return; }
    setBusy(true);
    setError('');
    try {
      const res = await api<{ updated: number }>('/products/bulk', {
        method: 'POST',
        body: {
          product_ids: [...chosen],
          ...(pct !== null ? { price_percent: pct } : {}),
          ...(category === NONE ? { clear_category: true } : category !== KEEP ? { category_id: category } : {}),
          ...(tax !== KEEP ? { tax_bp: Number(tax) } : {}),
        },
      });
      await client.invalidateQueries({ queryKey: ['catalog'] });
      setNotice(t('tools.updated', { count: res.updated }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  if (catalog.isPending) return <div aria-busy="true"><Skeleton className="h-40" /></div>;
  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col gap-2">
        <label className="flex min-h-11 items-center gap-2 font-medium text-text">
          <input type="checkbox" className="size-5 accent-primary" checked={products.length > 0 && chosen.size === products.length}
            onChange={(e) => setChosen(e.target.checked ? new Set(products.map((p) => p.id)) : new Set())} />
          {t('tools.all')}
        </label>
        <ul className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">
          {products.map((p) => (
            <li key={p.id}>
              <label className="flex min-h-11 items-center gap-2 text-text wrap-break-word">
                <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={chosen.has(p.id)}
                  onChange={(e) => {
                    const next = new Set(chosen);
                    if (e.target.checked) next.add(p.id); else next.delete(p.id);
                    setChosen(next);
                    setError('');
                  }} />
                {p.name}
              </label>
            </li>
          ))}
        </ul>
      </Card>
      <Card className="grid gap-3 sm:grid-cols-3">
        <TextField label={t('tools.percent')} inputMode="numeric" dir="ltr" value={percent} hint={t('tools.percentHint')}
          onChange={(e) => { setPercent(e.target.value); setError(''); }} />
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('tools.category')}
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={SELECT}>
            <option value={KEEP}>{t('tools.keep')}</option>
            <option value={NONE}>{t('tools.noCategory')}</option>
            {(catalog.data?.categories ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('tools.tax')}
          <select value={tax} onChange={(e) => setTax(e.target.value)} className={SELECT}>
            <option value={KEEP}>{t('tools.keep')}</option>
            <option value="1500">{t('tools.tax15')}</option>
            <option value="0">{t('tools.tax0')}</option>
          </select>
        </label>
      </Card>
      <p className="text-sm text-text-muted">{t('tools.chosen', { count: chosen.size })}</p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      <Button loading={busy} className="self-start" onClick={() => void apply()}>{t('tools.apply')}</Button>
    </div>
  );
}

function Files() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  async function download() {
    const blob = await apiBlob('/products/export');
    if (!blob) { setError(t('errors.unexpected')); return; }
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${t('tools.fileBase')}${XLSX_EXT}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function send(apply: boolean) {
    if (!file) { setError(t('tools.pickFile')); return; }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await api<Preview>(`/products/import?apply=${apply}`, { method: 'POST', body: form });
      setPreview(res);
      if (apply) {
        await client.invalidateQueries({ queryKey: ['catalog'] });
        await client.invalidateQueries({ queryKey: ['stock'] });
        setNotice(t('tools.imported', { create: res.create, update: res.update }));
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text">{t('tools.exportTitle')}</h2>
        <p className="text-sm text-text-muted">{t('tools.exportHint')}</p>
        <Button variant="secondary" className="self-start" onClick={() => void download()}>{t('tools.download')}</Button>
      </Card>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text">{t('tools.importTitle')}</h2>
        <p className="text-sm text-text-muted">{t('tools.importHint')}</p>
        <div className="flex flex-col gap-2">
          <FileButton label={t('tools.file')} accept=".xlsx,.csv"
            onFile={(f) => { setFile(f); setPreview(null); setError(''); setNotice(''); }} />
          <p className="text-sm text-text-muted wrap-break-word">{file ? t('tools.chosenFile', { name: file.name }) : t('tools.noFile')}</p>
        </div>
        {preview && !preview.applied ? (
          <div className="flex flex-col gap-2">
            <p className="text-text">{t('tools.willCreate', { count: preview.create })}</p>
            <p className="text-text">{t('tools.willUpdate', { count: preview.update })}</p>
            {preview.errors.length ? (
              <ul className="flex flex-col gap-1 text-sm text-danger">
                {preview.errors.map((e) => <li key={e} className="wrap-break-word">{e}</li>)}
              </ul>
            ) : null}
          </div>
        ) : null}
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
        <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
        <div className="flex flex-wrap gap-3">
          <Button variant={preview && !preview.applied ? 'secondary' : 'primary'} loading={busy} onClick={() => void send(false)}>{t('tools.preview')}</Button>
          {preview && !preview.applied && preview.create + preview.update > 0 ? (
            <Button loading={busy} onClick={() => void send(true)}>{t('tools.import')}</Button>
          ) : null}
        </div>
      </Card>
    </div>
  );
}

/** M11.10 (PRD 13.5): bulk edit, and Excel import/export, as two tabs of one screen. */
export function CatalogToolsPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<(typeof TABS)[number]>('bulk');
  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    const next = tab === 'bulk' ? 'files' : 'bulk';
    setTab(next);
    document.getElementById(`tools-tab-${next}`)?.focus();
  }
  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/stock" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('stock.count.back')}</Link>
      <h1 className="text-2xl text-text">{t('tools.title')}</h1>
      <div role="tablist" aria-label={t('tools.title')} onKeyDown={onKey} className="flex flex-wrap gap-2">
        {TABS.map((x) => (
          <button key={x} id={`tools-tab-${x}`} type="button" role="tab" aria-selected={tab === x} aria-controls="tools-panel"
            tabIndex={tab === x ? 0 : -1} onClick={() => setTab(x)}
            className="min-h-11 grow basis-36 rounded-button border border-border px-3 py-2 text-base text-text hover:bg-surface-2 aria-selected:border-primary aria-selected:bg-primary-tint aria-selected:font-semibold aria-selected:text-primary">
            {t(`tools.tabs.${x}`)}
          </button>
        ))}
      </div>
      <section id="tools-panel" role="tabpanel" aria-labelledby={`tools-tab-${tab}`}>
        {tab === 'bulk' ? <BulkEdit /> : <Files />}
      </section>
    </main>
  );
}
