import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { ArrowDown, ArrowUp, ArrowCounterClockwise, ArrowClockwise, CopySimple, DotsSixVertical, Eye, EyeSlash, Trash } from '@phosphor-icons/react';
import type { Field, FieldType, TenantConfig, View } from '@riwaq/config-schema';
import { Button, Card, Chip, Dialog, IconButton, SelectField, Skeleton, TextField } from '@riwaq/ui';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { formatDateTime } from '../renderer/format';
import { EntityForm } from '../renderer/views';
import {
  DesignerError, addField, addView, deleteField, deleteView, duplicateField, moveField, moveNav,
  recycleBin, restoreField, restoreView, toggleFieldHidden, toggleViewHidden, updateField,
} from './ops';
import { GalleryPanel } from './GalleryPanel';
import { HomePanel } from './HomePanel';
import { LogoPanel } from './LogoPanel';
import { MenuPanel } from './MenuPanel';
import { ModulesPanel } from './ModulesPanel';
import { PosPanel } from './PosPanel';
import { ReceiptPanel } from './ReceiptPanel';
import { useDesigner } from './store';
import { useSearchParams } from 'react-router';

const FIELD_TYPES: FieldType[] = [
  'short_text', 'long_text', 'number', 'money', 'percent', 'date', 'time', 'datetime', 'select', 'multiselect',
  'boolean', 'image', 'file', 'phone', 'email', 'location', 'relation', 'signature', 'rating', 'color', 'plate_sa', 'measurements',
];
const VIEW_TYPES: View['type'][] = ['list', 'form', 'kanban', 'calendar', 'cards', 'metrics'];

interface Draft { draft_version: number; published_version: number; config: TenantConfig }
interface Version { version: number; source: string; created_at: string; by: string }

function FieldRow({ field, index, count, selected, onSelect, onMove, onHide, onDelete, onDuplicate }: {
  field: Field; index: number; count: number; selected: boolean; onSelect: () => void;
  onMove: (to: number) => void; onHide: () => void; onDelete: () => void; onDuplicate: () => void;
}) {
  const { t } = useTranslation();
  const { attributes, listeners, setNodeRef, transform, transition } = useSortable({ id: field.key });
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`flex items-center gap-1 rounded-field border bg-surface p-1 ${selected ? 'border-primary' : 'border-border'}`}>
      <button type="button" {...attributes} {...listeners} aria-label={t('designer.drag', { name: field.label })}
        className="inline-flex size-11 cursor-grab items-center justify-center text-text-muted">
        <DotsSixVertical aria-hidden className="size-5" />
      </button>
      <button type="button" onClick={onSelect} aria-pressed={selected}
        className={`min-h-11 flex-1 truncate px-2 text-start ${field.hidden ? 'text-text-muted line-through' : 'text-text'}`}>
        {field.label}
        <span className="ms-2 text-xs text-text-muted">{t(`designer.types.${field.type}`)}</span>
      </button>
      {field.locked ? <Chip tone="info">{t('designer.locked')}</Chip> : null}
      <IconButton label={t('designer.moveUp', { name: field.label })} icon={<ArrowUp aria-hidden className="size-4" />} disabled={index === 0} onClick={() => onMove(index - 1)} />
      <IconButton label={t('designer.moveDown', { name: field.label })} icon={<ArrowDown aria-hidden className="size-4" />} disabled={index === count - 1} onClick={() => onMove(index + 1)} />
      <IconButton label={field.hidden ? t('designer.show') : t('designer.hide')} icon={field.hidden ? <Eye aria-hidden className="size-4" /> : <EyeSlash aria-hidden className="size-4" />} onClick={onHide} />
      <IconButton label={t('designer.duplicate')} icon={<CopySimple aria-hidden className="size-4" />} onClick={onDuplicate} />
      <IconButton label={t('designer.delete')} icon={<Trash aria-hidden className="size-4" />} onClick={onDelete} />
    </li>
  );
}

export function DesignerPage() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const { config, draftVersion, past, future, dirty, load, apply, undo, redo, markSaved } = useDesigner();
  const [entityKey, setEntityKey] = useState<string | null>(null);
  const [fieldKey, setFieldKey] = useState<string | null>(null);
  const [error, setError] = useState<string>();
  const [problems, setProblems] = useState<string[]>([]);
  const [notice, setNotice] = useState<string>();
  const [newType, setNewType] = useState<FieldType>('short_text');
  const [newName, setNewName] = useState('');
  const [viewType, setViewType] = useState<View['type']>('list');
  const [viewName, setViewName] = useState('');
  const [changes, setChanges] = useState<string[]>([]);
  const [params] = useSearchParams(); // ?panel=logo from the assistant's «خذني إلى هناك»
  const sensors = useSensors(useSensor(PointerSensor), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));

  const draft = useQuery({ queryKey: ['designer-draft'], queryFn: () => api<Draft>('/config/draft'), refetchOnWindowFocus: false });
  const versions = useQuery({ queryKey: ['designer-versions'], queryFn: () => api<{ items: Version[] }>('/config/versions') });

  useEffect(() => {
    if (draft.data) load(draft.data.config, draft.data.draft_version);
  }, [draft.data, load]);

  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'z') return;
      e.preventDefault();
      if (e.shiftKey) redo(); else undo();
    };
    const leave = (e: BeforeUnloadEvent) => { if (useDesigner.getState().dirty) e.preventDefault(); };
    window.addEventListener('keydown', keys);
    window.addEventListener('beforeunload', leave);
    return () => { window.removeEventListener('keydown', keys); window.removeEventListener('beforeunload', leave); };
  }, [undo, redo]);

  const entities = useMemo(() => (config?.entities ?? []).filter((e) => !e.deleted_at), [config]);
  const entity = entities.find((e) => e.key === (entityKey ?? entities.find((x) => x.storage === 'records')?.key ?? entities[0]?.key));
  const liveFields = entity?.fields.filter((f) => !f.deleted_at) ?? [];
  const field = liveFields.find((f) => f.key === fieldKey);

  function run(change: (cfg: TenantConfig) => TenantConfig) {
    if (!config) return;
    setError(undefined);
    setNotice(undefined);
    try {
      apply(change(config));
    } catch (err) {
      setError(err instanceof DesignerError ? t(err.messageKey) : t('errors.unexpected'));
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

  async function publish() {
    try {
      await api('/config/publish', { method: 'POST', body: { draft_version: useDesigner.getState().draftVersion } });
      await Promise.all([client.invalidateQueries({ queryKey: ['config'] }), client.invalidateQueries({ queryKey: ['designer-versions'] }),
        client.invalidateQueries({ queryKey: ['designer-draft'] })]);
      setChanges([]);
      setNotice(t('designer.published'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function restore(path: string) {
    try {
      await api(path, { method: 'POST' });
      await Promise.all([client.invalidateQueries({ queryKey: ['config'] }), client.invalidateQueries({ queryKey: ['designer-versions'] }),
        client.invalidateQueries({ queryKey: ['designer-draft'] })]);
      setNotice(t('designer.restored'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  function onDragEnd(event: DragEndEvent) {
    if (!entity || !event.over || event.active.id === event.over.id) return;
    const to = liveFields.findIndex((f) => f.key === event.over?.id);
    const target = entity.fields.indexOf(liveFields[to] as Field);
    run((c) => moveField(c, entity.key, String(event.active.id), target));
  }

  function submitField(e: FormEvent) {
    e.preventDefault();
    if (!entity || !config) return;
    try {
      const res = addField(config, entity.key, newType, newName);
      apply(res.cfg);
      setFieldKey(res.key);
      setNewName('');
      setError(undefined);
    } catch (err) {
      setError(err instanceof DesignerError ? t(err.messageKey) : t('errors.unexpected'));
    }
  }

  function submitView(e: FormEvent) {
    e.preventDefault();
    if (!entity || !config) return;
    try {
      apply(addView(config, viewType, entity.key, viewName).cfg);
      setViewName('');
      setError(undefined);
    } catch (err) {
      setError(err instanceof DesignerError ? t(err.messageKey) : t('errors.unexpected'));
    }
  }

  if (draft.isPending || !config) return <div className="p-6"><Skeleton className="h-60" /></div>;
  const views = config.views.filter((v) => !v.deleted_at);
  const viewByKey = new Map(views.map((v) => [v.key, v]));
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

      <div className="grid gap-4 xl:grid-cols-[18rem_minmax(0,1fr)_20rem]">
        {/* Library */}
        <section aria-label={t('designer.library')} className="flex flex-col gap-4">
          <Card className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold text-text">{t('designer.entities')}</h2>
            <ul className="flex flex-col gap-1">
              {entities.map((e) => (
                <li key={e.key}>
                  <button type="button" aria-pressed={e.key === entity?.key} onClick={() => { setEntityKey(e.key); setFieldKey(null); }}
                    className="min-h-11 w-full rounded-field px-3 text-start text-text aria-pressed:bg-primary-tint aria-pressed:text-primary">{e.label}</button>
                </li>
              ))}
            </ul>
          </Card>
          <Card className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold text-text">{t('designer.navigation')}</h2>
            <ol className="flex flex-col gap-1">
              {config.navigation.map((n, i) => {
                const v = viewByKey.get(n.view);
                if (!v) return null;
                return (
                  <li key={n.view} className="flex items-center gap-1">
                    <span className={`flex-1 truncate ${v.hidden ? 'text-text-muted line-through' : 'text-text'}`}>{v.label}</span>
                    <IconButton label={t('designer.moveUp', { name: v.label })} icon={<ArrowUp aria-hidden className="size-4" />} disabled={i === 0} onClick={() => run((c) => moveNav(c, n.view, i - 1))} />
                    <IconButton label={t('designer.moveDown', { name: v.label })} icon={<ArrowDown aria-hidden className="size-4" />} disabled={i === config.navigation.length - 1} onClick={() => run((c) => moveNav(c, n.view, i + 1))} />
                    <IconButton label={v.hidden ? t('designer.show') : t('designer.hide')} icon={v.hidden ? <Eye aria-hidden className="size-4" /> : <EyeSlash aria-hidden className="size-4" />} onClick={() => run((c) => toggleViewHidden(c, n.view))} />
                    <IconButton label={t('designer.delete')} icon={<Trash aria-hidden className="size-4" />} onClick={() => run((c) => deleteView(c, n.view))} />
                  </li>
                );
              })}
            </ol>
            <form onSubmit={submitView} className="flex flex-col gap-2 border-t border-border pt-3" noValidate>
              <SelectField label={t('designer.screenType')} placeholder={t('designer.screenType')} value={viewType}
                groups={[{ label: t('designer.screens'), options: VIEW_TYPES.map((v) => ({ value: v, label: t(`designer.views.${v}`) })) }]}
                onChange={(e) => setViewType(e.target.value as View['type'])} />
              <TextField label={t('designer.screenName')} value={viewName} onChange={(e) => setViewName(e.target.value)} />
              <Button type="submit" variant="secondary">{t('designer.addScreen')}</Button>
            </form>
          </Card>
          <LogoPanel focus={params.get('panel') === 'logo'} />
          <GalleryPanel run={run} />
          <PosPanel config={config} run={run} />
          <ReceiptPanel config={config} run={run} />
          <MenuPanel config={config} run={run} />
          <HomePanel config={config} run={run} />
          <ModulesPanel config={config} run={run} />
          <Card className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold text-text">{t('designer.bin')}</h2>
            <p className="text-sm text-text-muted">{t('designer.binHint')}</p>
            {bin.length === 0 ? <p className="text-text-muted">{t('designer.binEmpty')}</p> : (
              <ul className="flex flex-col gap-1">
                {bin.map((item) => (
                  <li key={`${item.kind}-${item.key}`} className="flex items-center justify-between gap-2">
                    <span className="truncate">{item.label}</span>
                    <Button variant="ghost" onClick={() => run((c) => item.kind === 'field' ? restoreField(c, item.entity, item.key) : restoreView(c, item.key))}>{t('designer.restore')}</Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card className="flex flex-col gap-2">
            <h2 className="text-lg font-semibold text-text">{t('designer.versions')}</h2>
            <ul className="flex flex-col gap-2">
              {(versions.data?.items ?? []).slice().reverse().map((v) => (
                <li key={v.version} className="flex flex-col gap-1 border-b border-border pb-2">
                  <span className="text-sm text-text">{t('designer.version', { n: v.version })} · {t(`designer.source_${v.source}`)}</span>
                  <span className="text-xs text-text-muted">{formatDateTime(v.created_at)}</span>
                  <Dialog trigger={<Button variant="ghost">{t('designer.restoreVersion')}</Button>} title={t('designer.restoreVersion')}
                    confirmLabel={t('designer.restore')} cancelLabel={t('designer.cancel')} onConfirm={() => restore(`/config/versions/${v.version}/restore`)} />
                </li>
              ))}
            </ul>
            <Dialog trigger={<Button variant="secondary">{t('designer.resetTemplate')}</Button>} title={t('designer.resetTemplate')}
              description={t('designer.resetConfirm')} confirmLabel={t('designer.resetTemplate')} cancelLabel={t('designer.cancel')} onConfirm={() => restore('/config/reset-template')} />
          </Card>
        </section>

        {/* Canvas */}
        <section aria-label={t('designer.canvas')} className="flex min-w-0 flex-col gap-3">
          {entity ? (
            <Card className="flex flex-col gap-3">
              <h2 className="text-lg font-semibold text-text">{t('designer.fields')}: {entity.label}</h2>
              <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
                <SortableContext items={liveFields.map((f) => f.key)} strategy={verticalListSortingStrategy}>
                  <ul className="flex flex-col gap-2">
                    {liveFields.map((f, i) => (
                      <FieldRow key={f.key} field={f} index={i} count={liveFields.length} selected={f.key === fieldKey}
                        onSelect={() => setFieldKey(f.key)}
                        onMove={(to) => run((c) => moveField(c, entity.key, f.key, entity.fields.indexOf(liveFields[to] as Field)))}
                        onHide={() => run((c) => toggleFieldHidden(c, entity.key, f.key))}
                        onDelete={() => run((c) => deleteField(c, entity.key, f.key))}
                        onDuplicate={() => run((c) => duplicateField(c, entity.key, f.key, t('designer.copySuffix', { name: f.label })))} />
                    ))}
                  </ul>
                </SortableContext>
              </DndContext>
              {/* Wraps instead of overflowing: it used to slide under the properties column. */}
              <form onSubmit={submitField} className="flex flex-wrap items-end gap-2 border-t border-border pt-3" noValidate>
                <SelectField label={t('designer.fieldType')} placeholder={t('designer.fieldType')} value={newType} className="min-w-40 flex-1"
                  groups={[{ label: t('designer.fields'), options: FIELD_TYPES.map((x) => ({ value: x, label: t(`designer.types.${x}`) })) }]}
                  onChange={(e) => setNewType(e.target.value as FieldType)} />
                <TextField label={t('designer.fieldName')} value={newName} onChange={(e) => setNewName(e.target.value)} className="min-w-40 flex-1" />
                <Button type="submit" className="shrink-0">{t('designer.addField')}</Button>
              </form>
            </Card>
          ) : null}
          {entity ? (
            <Card className="flex flex-col gap-3">
              <h2 className="text-lg font-semibold text-text">{t('designer.preview')}</h2>
              <p className="text-sm text-text-muted">{t('designer.previewHint')}</p>
              <EntityForm key={JSON.stringify(liveFields.map((f) => [f.key, f.label, f.hidden, f.type]))} entity={entity}
                view={{ key: 'preview', label: entity.label, type: 'form', entity: entity.key }} onSubmit={() => undefined} />
            </Card>
          ) : null}
        </section>

        {/* Properties */}
        <section aria-label={t('designer.properties')}>
          <Card className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold text-text">{t('designer.properties')}</h2>
            {field && entity ? (
              <>
                <TextField label={t('designer.label')} value={field.label}
                  onChange={(e) => run((c) => updateField(c, entity.key, field.key, { label: e.target.value || ' ' }))} />
                <TextField label={t('designer.help')} value={field.help ?? ''} maxLength={200}
                  onChange={(e) => run((c) => updateField(c, entity.key, field.key, { help: e.target.value || undefined }))} />
                <label className="inline-flex min-h-11 items-center gap-3 text-text">
                  <input type="checkbox" className="size-5 accent-primary" checked={field.required ?? false}
                    onChange={(e) => run((c) => updateField(c, entity.key, field.key, { required: e.target.checked }))} />
                  {t('designer.required')}
                </label>
                {field.type === 'select' || field.type === 'multiselect' ? (
                  <fieldset className="flex flex-col gap-2">
                    <legend className="text-sm font-medium text-text">{t('designer.options')}</legend>
                    {(field.options ?? []).map((o, i) => (
                      <TextField key={o.value} label={t('designer.option', { n: i + 1 })} value={o.label}
                        onChange={(e) => run((c) => updateField(c, entity.key, field.key, {
                          options: (field.options ?? []).map((x) => (x.value === o.value ? { ...x, label: e.target.value || ' ' } : x)),
                        }))} />
                    ))}
                    <Button variant="ghost" onClick={() => run((c) => updateField(c, entity.key, field.key, {
                      options: [...(field.options ?? []), { value: `opt_${(field.options?.length ?? 0) + 1}_${Date.now() % 1000}`, label: t('designer.option', { n: (field.options?.length ?? 0) + 1 }) }],
                    }))}>{t('designer.addOption')}</Button>
                  </fieldset>
                ) : null}
              </>
            ) : <p className="text-text-muted">{t('designer.selectField')}</p>}
          </Card>
        </section>
      </div>
    </main>
  );
}
