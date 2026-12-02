import { ArrowClockwise, ArrowCounterClockwise } from '@phosphor-icons/react';
import type { TenantConfig } from '@riwaq/config-schema';
import { Button, Card, Dialog, IconButton, Skeleton } from '@riwaq/ui';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSearchParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { formatDateTime } from '../renderer/format';
import { FieldsTab } from './FieldsTab';
import { HomePanel } from './HomePanel';
import { LogoPanel } from './LogoPanel';
import { MenuPanel } from './MenuPanel';
import { ModulesPanel } from './ModulesPanel';
import { DesignerError, recycleBin, restoreField, restoreView } from './ops';
import { PosPanel } from './PosPanel';
import { ReceiptPanel } from './ReceiptPanel';
import { BusinessTypePanel } from './BusinessTypePanel';
import { useDesigner } from './store';

interface Draft { draft_version: number; published_version: number; config: TenantConfig }
interface Version { version: number; source: string; created_at: string; by: string }

const TABS = ['fields', 'cashier', 'logo', 'home', 'advanced'] as const;
/** The public menu is built in M13; until then its settings have no tab (owner, 2026-12-01).
 * The panel stays reachable at ?tab=menu so its tests keep running. */
const UNLISTED = 'menu';
type Tab = (typeof TABS)[number] | typeof UNLISTED;

/** Designer (PRD 9.4) as clear tabs: one tab, one task. */
export function DesignerPage() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { config, draftVersion, past, future, dirty, load, apply, undo, redo, markSaved } = useDesigner();
  const [error, setError] = useState<string>();
  const [problems, setProblems] = useState<string[]>([]);
  const [notice, setNotice] = useState<string>();
  const [changes, setChanges] = useState<string[]>([]);
  const [params, setParams] = useSearchParams();
  const asked = params.get('tab') ?? params.get('panel'); // ?panel=logo from the assistant's «خذني إلى هناك»
  const tab: Tab = asked === UNLISTED ? UNLISTED : (TABS.find((x) => x === asked) ?? 'fields');

  const draft = useQuery({ queryKey: ['designer-draft'], queryFn: () => api<Draft>('/config/draft'), refetchOnWindowFocus: false });
  const versions = useQuery({ queryKey: ['designer-versions'], queryFn: () => api<{ items: Version[] }>('/config/versions') });

  useEffect(() => {
    if (draft.data) load(draft.data.config, draft.data.draft_version);
  }, [draft.data, load]);

  useEffect(() => {
    const keys = (e: globalThis.KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'z') return;
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
    };
    const leave = (e: BeforeUnloadEvent) => { if (useDesigner.getState().dirty) e.preventDefault(); };
    window.addEventListener('keydown', keys);
    window.addEventListener('beforeunload', leave);
    return () => { window.removeEventListener('keydown', keys); window.removeEventListener('beforeunload', leave); };
  }, [undo, redo]);

  /** Applies a change to the draft; false (with a message) when it is not allowed. */
  function run(change: (cfg: TenantConfig) => TenantConfig): boolean {
    if (!config) return false;
    setError(undefined);
    setNotice(undefined);
    try {
      apply(change(config));
      return true;
    } catch (err) {
      setError(err instanceof DesignerError ? t(err.messageKey) : t('errors.unexpected'));
      return false;
    }
  }

  async function save(): Promise<boolean> {
    if (!config) return false;
    setError(undefined);
    setProblems([]);
    try {
      const res = await api<{ draft_version: number; changes: string[] }>('/config/draft', { method: 'PUT', body: { config, draft_version: draftVersion } });
      markSaved(res.draft_version);
      setChanges(res.changes);
      setNotice(t('designer.saved'));
      return true;
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        setProblems(err.problems.map((p) => p.message));
      } else setError(t('errors.unexpected'));
      return false;
    }
  }

  async function prepareDiff() {
    if (dirty && !(await save())) return;
    const res = await api<{ changes: string[] }>('/config/diff');
    setChanges(res.changes);
  }

  function reloadAll() {
    return Promise.all([client.invalidateQueries({ queryKey: ['config'] }), client.invalidateQueries({ queryKey: ['designer-versions'] }),
      client.invalidateQueries({ queryKey: ['designer-draft'] })]);
  }

  async function publish() {
    try {
      await api('/config/publish', { method: 'POST', body: { draft_version: useDesigner.getState().draftVersion } });
      await reloadAll();
      setChanges([]);
      setNotice(t('designer.published'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function restore(path: string) {
    try {
      await api(path, { method: 'POST' });
      await reloadAll();
      setNotice(t('designer.restored'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  function choose(next: Tab) {
    setParams({ tab: next }, { replace: true });
  }

  function onTabKey(e: KeyboardEvent) {
    // RTL: the left arrow moves forward.
    const step = e.key === 'ArrowLeft' ? 1 : e.key === 'ArrowRight' ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const at = TABS.findIndex((x) => x === tab);
    const next = TABS[(at + step + TABS.length) % TABS.length] as Tab;
    choose(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  if (draft.isPending || !config) return <div className="p-6"><Skeleton className="h-60" /></div>;
  const bin = recycleBin(config);

  return (
    <main className="flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('designer.title')}</h1>
        <div className="flex flex-wrap gap-2">
          <IconButton label={t('designer.undo')} icon={<ArrowCounterClockwise aria-hidden className="size-5 rtl:-scale-x-100" />} disabled={past.length === 0} onClick={undo} />
          <IconButton label={t('designer.redo')} icon={<ArrowClockwise aria-hidden className="size-5 rtl:-scale-x-100" />} disabled={future.length === 0} onClick={redo} />
          <Button variant="secondary" disabled={!dirty} onClick={() => void save()}>{t('designer.saveDraft')}</Button>
          <Dialog
            trigger={<Button onClick={() => void prepareDiff()}>{t('designer.publish')}</Button>}
            title={t('designer.publishConfirm')}
            description={changes.length ? `${t('designer.changes')}: ${changes.join(t('renderer.listSeparator'))}` : t('designer.noChanges')}
            confirmLabel={t('designer.publish')} cancelLabel={t('designer.cancel')} onConfirm={publish} />
        </div>
      </div>
      <div aria-live="polite">
        {notice ? <p role="status" className="text-success">{notice}</p> : null}
        {error ? <div role="alert" className="text-danger"><p>{error}</p>{problems.length ? <ul className="list-disc ps-6">{problems.map((p) => <li key={p}>{p}</li>)}</ul> : null}</div> : null}
      </div>

      {/* Wraps on small screens: every tab stays readable. */}
      <div role="tablist" aria-label={t('designer.title')} onKeyDown={onTabKey} className="flex flex-wrap gap-2">
        {TABS.map((x) => (
          <button key={x} id={`tab-${x}`} type="button" role="tab" aria-selected={tab === x} aria-controls="designer-panel" tabIndex={tab === x || (tab === UNLISTED && x === TABS[0]) ? 0 : -1} onClick={() => choose(x)}
            className="min-h-11 grow basis-36 rounded-button border border-border px-3 py-2 text-base text-text hover:bg-surface-2 aria-selected:border-primary aria-selected:bg-primary-tint aria-selected:font-semibold aria-selected:text-primary">
            {t(`designer.tabs.${x}`)}
          </button>
        ))}
      </div>

      <div id="designer-panel" role="tabpanel" {...(tab === UNLISTED ? { 'aria-label': t('designer.tabs.menu') } : { 'aria-labelledby': `tab-${tab}` })}>
        {tab === 'fields' ? <FieldsTab config={config} run={run} /> : null}
        {tab === 'cashier' ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <PosPanel config={config} run={run} />
            <ReceiptPanel config={config} run={run} />
          </div>
        ) : null}
        {tab === 'menu' ? <div className="max-w-2xl"><MenuPanel config={config} run={run} /></div> : null}
        {tab === 'logo' ? <div className="max-w-2xl"><LogoPanel focus={params.get('panel') === 'logo'} /></div> : null}
        {tab === 'home' ? <div className="max-w-2xl"><HomePanel config={config} run={run} /></div> : null}
        {tab === 'advanced' ? (
          <div className="grid gap-4 lg:grid-cols-2">
            <ModulesPanel config={config} run={run} />
            <section aria-label={t('designer.bin')}>
              <Card className="flex flex-col gap-2">
                <h2 className="text-lg font-semibold text-text">{t('designer.bin')}</h2>
                <p className="text-sm text-text-muted">{t('designer.binHint')}</p>
                {bin.length === 0 ? <p className="text-text-muted">{t('designer.binEmpty')}</p> : (
                  <ul className="flex flex-col gap-1">
                    {bin.map((item) => (
                      <li key={`${item.kind}-${item.key}`} className="flex flex-wrap items-center justify-between gap-2">
                        <span className="wrap-break-word">{item.label}</span>
                        <Button variant="ghost" onClick={() => run((c) => item.kind === 'field' ? restoreField(c, item.entity, item.key) : restoreView(c, item.key))}>{t('designer.restore')}</Button>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </section>
            <BusinessTypePanel onChanged={reloadAll} />
            <section aria-label={t('designer.versions')}>
              <Card className="flex flex-col gap-2">
                <h2 className="text-lg font-semibold text-text">{t('designer.versions')}</h2>
                <ul className="flex flex-col gap-2">
                  {(versions.data?.items ?? []).slice().reverse().map((v) => (
                    <li key={v.version} className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
                      <span className="flex flex-col">
                        <span className="text-sm text-text">{t('designer.version', { n: v.version })} · {t(`designer.source_${v.source}`)}</span>
                        <span className="text-xs text-text-muted">{formatDateTime(v.created_at)}</span>
                      </span>
                      <Dialog trigger={<Button variant="ghost">{t('designer.restoreVersion')}</Button>} title={t('designer.restoreVersion')}
                        confirmLabel={t('designer.restore')} cancelLabel={t('designer.cancel')} onConfirm={() => restore(`/config/versions/${v.version}/restore`)} />
                    </li>
                  ))}
                </ul>
                <Dialog trigger={<Button variant="secondary">{t('designer.resetTemplate')}</Button>} title={t('designer.resetTemplate')}
                  description={t('designer.resetConfirm')} confirmLabel={t('designer.resetTemplate')} cancelLabel={t('designer.cancel')} onConfirm={() => restore('/config/reset-template')} />
              </Card>
            </section>
          </div>
        ) : null}
      </div>
    </main>
  );
}
