import { DndContext, KeyboardSensor, PointerSensor, closestCenter, useSensor, useSensors, type DragEndEvent } from '@dnd-kit/core';
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { DotsSixVertical, DotsThree } from '@phosphor-icons/react';
import type { Entity, Field, FieldType, TenantConfig, View } from '@riwaq/config-schema';
import { Button, Card, Chip, Dialog, Menu, SelectField, TextField } from '@riwaq/ui';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { EntityForm } from '../renderer/views';
import { GalleryPanel } from './GalleryPanel';
import {
  addField, addView, deleteField, deleteView, duplicateField, moveField, moveNav, toggleFieldHidden, toggleViewHidden, updateField,
} from './ops';

type Run = (change: (cfg: TenantConfig) => TenantConfig) => boolean;

/** The eight types most shops need; the rest are one tap away under «المزيد». */
const COMMON: FieldType[] = ['short_text', 'number', 'money', 'date', 'select', 'boolean', 'phone', 'image'];
const MORE: FieldType[] = [
  'long_text', 'percent', 'time', 'datetime', 'multiselect', 'email', 'location', 'signature', 'rating', 'color', 'plate_sa', 'measurements',
];
const VIEW_TYPES: View['type'][] = ['list', 'form', 'kanban', 'calendar', 'cards', 'metrics'];

/** Fields the system itself relies on (name, price ...): renaming them needs a confirmation. */
function isSystemField(entity: Entity, field: Field): boolean {
  return Boolean(field.locked) || (entity.storage === 'core' && !field.key.startsWith('f_'));
}

function FieldRow({ field, index, count, selected, onSelect, onMove, onHide, onDelete, onDuplicate }: {
  field: Field; index: number; count: number; selected: boolean; onSelect: () => void;
  onMove: (to: number) => void; onHide: () => void; onDelete: () => void; onDuplicate: () => void;
}) {
  const { t } = useTranslation();
  const { attributes, listeners, setNodeRef, transform, transition } = useSortable({ id: field.key });
  return (
    <li ref={setNodeRef} style={{ transform: CSS.Transform.toString(transform), transition }}
      className={`flex items-center gap-1 rounded-field border bg-surface ${selected ? 'border-primary' : 'border-border'}`}>
      <button type="button" aria-label={t('designer.drag', { name: field.label })} title={t('designer.drag', { name: field.label })} {...attributes} {...listeners}
        className="inline-flex size-11 shrink-0 cursor-grab touch-none items-center justify-center text-text-muted">
        <DotsSixVertical aria-hidden className="size-5" />
      </button>
      <button type="button" onClick={onSelect} aria-pressed={selected}
        className="flex min-h-11 min-w-0 flex-1 flex-wrap items-center gap-x-2 px-2 py-1 text-start">
        <span className={`wrap-break-word ${field.hidden ? 'text-text-muted line-through' : 'text-text'}`}>{field.label}</span>
        <span className="text-xs text-text-muted">{t(`designer.types.${field.type}`)}</span>
        {field.locked ? <Chip tone="info">{t('designer.locked')}</Chip> : null}
      </button>
      <Menu label={t('designer.actions', { name: field.label })} trigger={<DotsThree aria-hidden className="size-6" />}
        items={[
          { label: t('designer.edit'), onSelect },
          { label: t('designer.moveUp', { name: field.label }), disabled: index === 0, onSelect: () => onMove(index - 1) },
          { label: t('designer.moveDown', { name: field.label }), disabled: index === count - 1, onSelect: () => onMove(index + 1) },
          { label: field.hidden ? t('designer.show') : t('designer.hide'), onSelect: onHide },
          { label: t('designer.duplicate'), onSelect: onDuplicate },
          { label: t('designer.delete'), onSelect: onDelete },
        ]} />
    </li>
  );
}

function FieldProperties({ entity, field, run }: { entity: Entity; field: Field; run: Run }) {
  const { t } = useTranslation();
  const [unlocked, setUnlocked] = useState(false);
  const system = isSystemField(entity, field) && !unlocked;
  return (
    <>
      {system ? (
        <div className="flex flex-col gap-2">
          <p className="text-sm text-text-muted">{t('designer.label')}</p>
          <p className="font-medium text-text wrap-break-word">{field.label}</p>
          <Dialog trigger={<Button variant="secondary">{t('designer.renameSystem')}</Button>} title={t('designer.renameSystemTitle', { name: field.label })}
            description={t('designer.renameSystemHint')} confirmLabel={t('designer.renameSystemYes')} cancelLabel={t('designer.cancel')}
            onConfirm={() => setUnlocked(true)} />
        </div>
      ) : (
        <TextField label={t('designer.label')} value={field.label} maxLength={60}
          onChange={(e) => run((c) => updateField(c, entity.key, field.key, { label: e.target.value || ' ' }))} />
      )}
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
  );
}

function TypeButtons({ types, value, onChange }: { types: FieldType[]; value: FieldType; onChange: (t: FieldType) => void }) {
  const { t } = useTranslation();
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {types.map((x) => (
        <button key={x} type="button" role="radio" aria-checked={value === x} onClick={() => onChange(x)}
          className="min-h-11 rounded-button border border-border-input px-2 py-1 text-base text-text wrap-break-word aria-checked:border-primary aria-checked:bg-primary-tint aria-checked:text-primary">
          {t(`designer.types.${x}`)}
        </button>
      ))}
    </div>
  );
}

/** «الشاشات والحقول»: what is stored, its fields, how it looks, and the menu of screens. */
export function FieldsTab({ config, run }: { config: TenantConfig; run: Run }) {
  const { t } = useTranslation();
  const [entityKey, setEntityKey] = useState<string | null>(null);
  const [fieldKey, setFieldKey] = useState<string | null>(null);
  const [newType, setNewType] = useState<FieldType>('short_text');
  const [newName, setNewName] = useState('');
  const [viewType, setViewType] = useState<View['type']>('list');
  const [viewName, setViewName] = useState('');
  const sensors = useSensors(useSensor(PointerSensor), useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }));

  const entities = config.entities.filter((e) => !e.deleted_at);
  const entity = entities.find((e) => e.key === (entityKey ?? entities.find((x) => x.storage === 'records')?.key ?? entities[0]?.key));
  const liveFields = entity?.fields.filter((f) => !f.deleted_at) ?? [];
  const field = liveFields.find((f) => f.key === fieldKey);
  const viewByKey = new Map(config.views.filter((v) => !v.deleted_at).map((v) => [v.key, v]));
  const nav = config.navigation.filter((n) => viewByKey.has(n.view));
  const product = entities.find((e) => e.key === 'product');

  function onDragEnd(event: DragEndEvent) {
    if (!entity || !event.over || event.active.id === event.over.id) return;
    const to = liveFields.findIndex((f) => f.key === event.over?.id);
    const target = entity.fields.indexOf(liveFields[to] as Field);
    run((c) => moveField(c, entity.key, String(event.active.id), target));
  }

  function submitField(e: FormEvent) {
    e.preventDefault();
    if (!entity) return;
    let key = '';
    const ok = run((c) => {
      const res = addField(c, entity.key, newType, newName);
      key = res.key;
      return res.cfg;
    });
    if (ok) {
      setFieldKey(key);
      setNewName('');
    }
  }

  function submitView(e: FormEvent) {
    e.preventDefault();
    if (entity && run((c) => addView(c, viewType, entity.key, viewName).cfg)) setViewName('');
  }

  return (
    <div className="flex flex-col gap-4">
      {product ? (
        <p className="rounded-card border border-border bg-surface p-3 text-text">
          {t('designer.notProducts')}{' '}
          <Link to="/app/products" className="font-medium text-primary underline">{t('designer.goTo', { items: (product.label_plural ?? '').replace(/^ال/, ''), name: product.label_plural })}</Link>
        </p>
      ) : null}
      <div className="grid gap-4 xl:grid-cols-2">
        <section aria-label={t('designer.library')} className="flex min-w-0 flex-col gap-4">
          <Card className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold text-text">{t('designer.entities')}</h2>
            <ul className="flex flex-wrap gap-2">
              {entities.map((e) => (
                <li key={e.key}>
                  <button type="button" aria-pressed={e.key === entity?.key} onClick={() => { setEntityKey(e.key); setFieldKey(null); }}
                    className="min-h-11 rounded-full border border-border px-4 py-1 text-text wrap-break-word aria-pressed:border-primary aria-pressed:bg-primary-tint aria-pressed:text-primary">{e.label}</button>
                </li>
              ))}
            </ul>
          </Card>
          {entity ? (
            <Card className="flex flex-col gap-3">
              <h2 className="text-lg font-semibold text-text">{t('designer.fieldsOf', { name: entity.label })}</h2>
              <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
                <SortableContext items={liveFields.map((f) => f.key)} strategy={verticalListSortingStrategy}>
                  <ul className="flex flex-col gap-2">
                    {liveFields.map((f, i) => (
                      <FieldRow key={f.key} field={f} index={i} count={liveFields.length} selected={f.key === fieldKey}
                        onSelect={() => setFieldKey(f.key === fieldKey ? null : f.key)}
                        onMove={(to) => run((c) => moveField(c, entity.key, f.key, entity.fields.indexOf(liveFields[to] as Field)))}
                        onHide={() => run((c) => toggleFieldHidden(c, entity.key, f.key))}
                        onDelete={() => run((c) => deleteField(c, entity.key, f.key))}
                        onDuplicate={() => run((c) => duplicateField(c, entity.key, f.key, t('designer.copySuffix', { name: f.label })))} />
                    ))}
                  </ul>
                </SortableContext>
              </DndContext>
              <form onSubmit={submitField} className="flex flex-col gap-3 border-t border-border pt-3" noValidate>
                <h3 className="font-semibold text-text">{t('designer.newField')}</h3>
                <div role="radiogroup" aria-label={t('designer.fieldType')} className="flex flex-col gap-2">
                  <TypeButtons types={COMMON} value={newType} onChange={setNewType} />
                  <details>
                    <summary className="min-h-11 cursor-pointer content-center text-text">{t('shell.more')}</summary>
                    <TypeButtons types={MORE} value={newType} onChange={setNewType} />
                  </details>
                </div>
                <TextField label={t('designer.fieldName')} value={newName} maxLength={60} onChange={(e) => setNewName(e.target.value)} />
                <Button type="submit">{t('designer.addField')}</Button>
              </form>
            </Card>
          ) : null}
        </section>

        <div className="flex min-w-0 flex-col gap-4">
          <section aria-label={t('designer.properties')}>
            <Card className="flex flex-col gap-3">
              <h2 className="text-lg font-semibold text-text">{t('designer.properties')}</h2>
              {field && entity
                ? <FieldProperties key={field.key} entity={entity} field={field} run={run} />
                : <p className="text-text-muted">{t('designer.selectField')}</p>}
            </Card>
          </section>
          {entity ? (
            <section aria-label={t('designer.canvas')}>
              <Card className="flex flex-col gap-3">
                <h2 className="text-lg font-semibold text-text">{t('designer.preview')}</h2>
                <p className="text-sm text-text-muted">{t('designer.previewHint')}</p>
                <EntityForm key={JSON.stringify(liveFields.map((f) => [f.key, f.label, f.hidden, f.type]))} entity={entity} preview
                  view={{ key: 'preview', label: entity.label, type: 'form', entity: entity.key }} onSubmit={() => undefined} />
              </Card>
            </section>
          ) : null}
        </div>
      </div>

      <section aria-label={t('designer.screens')} className="grid gap-4 xl:grid-cols-2">
        <Card className="flex flex-col gap-3">
          <h2 className="text-lg font-semibold text-text">{t('designer.navigation')}</h2>
          <p className="text-sm text-text-muted">{t('designer.navigationHint')}</p>
          <ol className="flex flex-col gap-1">
            {nav.map((n, i) => {
              const v = viewByKey.get(n.view) as View;
              const at = config.navigation.indexOf(n);
              return (
                <li key={n.view} className="flex items-center gap-1 rounded-field border border-border ps-3">
                  <span className={`min-w-0 flex-1 py-2 wrap-break-word ${v.hidden ? 'text-text-muted line-through' : 'text-text'}`}>{v.label}</span>
                  <Menu label={t('designer.actions', { name: v.label })} trigger={<DotsThree aria-hidden className="size-6" />}
                    items={[
                      { label: t('designer.moveUp', { name: v.label }), disabled: i === 0, onSelect: () => run((c) => moveNav(c, n.view, at - 1)) },
                      { label: t('designer.moveDown', { name: v.label }), disabled: i === nav.length - 1, onSelect: () => run((c) => moveNav(c, n.view, at + 1)) },
                      { label: v.hidden ? t('designer.show') : t('designer.hide'), onSelect: () => run((c) => toggleViewHidden(c, n.view)) },
                      { label: t('designer.delete'), onSelect: () => run((c) => deleteView(c, n.view)) },
                    ]} />
                </li>
              );
            })}
          </ol>
          {entity ? (
            <form onSubmit={submitView} className="flex flex-col gap-2 border-t border-border pt-3" noValidate>
              <h3 className="font-semibold text-text">{t('designer.newScreen', { name: entity.label_plural ?? entity.label })}</h3>
              <SelectField label={t('designer.screenType')} placeholder={t('designer.screenType')} value={viewType}
                groups={[{ label: t('designer.screens'), options: VIEW_TYPES.map((v) => ({ value: v, label: t(`designer.views.${v}`) })) }]}
                onChange={(e) => setViewType(e.target.value as View['type'])} />
              <TextField label={t('designer.screenName')} value={viewName} maxLength={60} onChange={(e) => setViewName(e.target.value)} />
              <Button type="submit" variant="secondary">{t('designer.addScreen')}</Button>
            </form>
          ) : null}
        </Card>
        <GalleryPanel config={config} run={run} />
      </section>
    </div>
  );
}
