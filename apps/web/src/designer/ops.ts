/**
 * Designer operations (PRD 9.4) as pure functions over the tenant config. Each returns a new
 * config (never mutates) or throws DesignerError with an Arabic i18n key. The server
 * re-validates everything on save/publish; these give instant feedback and power undo/redo.
 */
import type { Entity, Field, FieldType, TenantConfig, View } from '@riwaq/config-schema';

export class DesignerError extends Error {
  constructor(public readonly messageKey: string) {
    super(messageKey);
  }
}

const clone = <T,>(v: T): T => structuredClone(v);
const now = () => new Date().toISOString();

/** Keys must be ASCII (schema); labels are Arabic, so keys are generated. */
export function newKey(prefix: string, taken: Iterable<string>): string {
  const used = new Set(taken);
  for (;;) {
    const key = `${prefix}_${Math.random().toString(36).slice(2, 8)}`;
    if (!used.has(key)) return key;
  }
}

function entityOf(cfg: TenantConfig, key: string): Entity {
  const e = cfg.entities.find((x) => x.key === key && !x.deleted_at);
  if (!e) throw new DesignerError('designer.errors.notFound');
  return e;
}

function fieldOf(entity: Entity, key: string): Field {
  const f = entity.fields.find((x) => x.key === key);
  if (!f) throw new DesignerError('designer.errors.notFound');
  return f;
}

export function addField(cfg: TenantConfig, entityKey: string, type: FieldType, label: string): { cfg: TenantConfig; key: string } {
  const name = label.trim();
  if (!name) throw new DesignerError('errors.required');
  const next = clone(cfg);
  const entity = entityOf(next, entityKey);
  if (entity.fields.filter((f) => !f.deleted_at).length >= 200) throw new DesignerError('designer.errors.limit');
  const key = newKey('f', entity.fields.map((f) => f.key));
  const field: Field = { key, label: name, type, show_in: ['list', 'detail'] };
  if (type === 'select' || type === 'multiselect') {
    field.options = [{ value: 'opt_1', label: 'خيار 1' }, { value: 'opt_2', label: 'خيار 2' }];
  }
  if (type === 'measurements') field.measurement_parts = [{ value: 'length', label: 'الطول' }];
  if (type === 'relation') {
    const target = next.entities.find((e) => !e.deleted_at && e.key !== entityKey);
    if (!target) throw new DesignerError('designer.errors.noRelationTarget');
    field.relation_entity = target.key;
  }
  entity.fields.push(field);
  // Form screens list their fields by section: append the new field to the last section of
  // every form for this entity, otherwise it would never appear where data is entered.
  for (const view of next.views) {
    if (view.entity !== entityKey || view.type !== 'form' || view.deleted_at) continue;
    const last = view.sections?.at(-1);
    if (last) last.fields.push(key);
  }
  return { cfg: next, key };
}

export function updateField(cfg: TenantConfig, entityKey: string, fieldKey: string, patch: Partial<Field>): TenantConfig {
  const next = clone(cfg);
  const field = fieldOf(entityOf(next, entityKey), fieldKey);
  if (field.locked && ('type' in patch || 'locked' in patch)) throw new DesignerError('designer.errors.locked');
  Object.assign(field, patch);
  if (field.label.trim() === '') throw new DesignerError('errors.required');
  return next;
}

export function toggleFieldHidden(cfg: TenantConfig, entityKey: string, fieldKey: string): TenantConfig {
  const field = fieldOf(entityOf(cfg, entityKey), fieldKey);
  return updateField(cfg, entityKey, fieldKey, { hidden: !field.hidden });
}

/** Soft delete: kept 30 days in the recycle bin. Locked (regulatory) fields refuse. */
export function deleteField(cfg: TenantConfig, entityKey: string, fieldKey: string): TenantConfig {
  const next = clone(cfg);
  const field = fieldOf(entityOf(next, entityKey), fieldKey);
  if (field.locked) throw new DesignerError('designer.errors.locked');
  field.deleted_at = now();
  for (const view of next.views) {
    if (view.entity !== entityKey) continue;
    if (view.columns) view.columns = view.columns.filter((c) => c !== fieldKey);
    for (const s of view.sections ?? []) s.fields = s.fields.filter((k) => k !== fieldKey);
    if (view.stage_field === fieldKey || view.date_field === fieldKey) view.deleted_at = now();
    if (view.metrics) view.metrics = view.metrics.filter((m) => m.field !== fieldKey) as View['metrics'];
  }
  const deletedViews = new Set(next.views.filter((v) => v.deleted_at).map((v) => v.key));
  next.navigation = next.navigation.filter((n) => !deletedViews.has(n.view));
  return next;
}

export function restoreField(cfg: TenantConfig, entityKey: string, fieldKey: string): TenantConfig {
  const next = clone(cfg);
  delete fieldOf(entityOf(next, entityKey), fieldKey).deleted_at;
  return next;
}

export function duplicateField(cfg: TenantConfig, entityKey: string, fieldKey: string, copyLabel: string): TenantConfig {
  const next = clone(cfg);
  const entity = entityOf(next, entityKey);
  const index = entity.fields.findIndex((f) => f.key === fieldKey);
  const original = entity.fields[index];
  if (!original) throw new DesignerError('designer.errors.notFound');
  const copy: Field = { ...clone(original), key: newKey('f', entity.fields.map((f) => f.key)), label: copyLabel, locked: false };
  delete copy.deleted_at;
  entity.fields.splice(index + 1, 0, copy);
  return next;
}

export function moveField(cfg: TenantConfig, entityKey: string, fieldKey: string, toIndex: number): TenantConfig {
  const next = clone(cfg);
  const entity = entityOf(next, entityKey);
  const from = entity.fields.findIndex((f) => f.key === fieldKey);
  if (from < 0) throw new DesignerError('designer.errors.notFound');
  const [item] = entity.fields.splice(from, 1);
  entity.fields.splice(Math.max(0, Math.min(toIndex, entity.fields.length)), 0, item as Field);
  return next;
}

export function addView(cfg: TenantConfig, type: View['type'], entityKey: string, label: string): { cfg: TenantConfig; key: string } {
  const name = label.trim();
  if (!name) throw new DesignerError('errors.required');
  const next = clone(cfg);
  const entity = entityOf(next, entityKey);
  if (next.views.filter((v) => !v.deleted_at).length >= 40) throw new DesignerError('designer.errors.limit');
  const live = entity.fields.filter((f) => !f.deleted_at);
  const key = newKey('v', next.views.map((v) => v.key));
  const view: View = { key, label: name, type, entity: entityKey };
  if (type === 'kanban') {
    const stage = live.find((f) => f.type === 'select' && (f.options?.length ?? 0) > 0);
    if (!stage) throw new DesignerError('designer.errors.kanbanNeedsSelect');
    view.stage_field = stage.key;
  }
  if (type === 'calendar') {
    const date = live.find((f) => f.type === 'date' || f.type === 'datetime');
    if (!date) throw new DesignerError('designer.errors.calendarNeedsDate');
    view.date_field = date.key;
  }
  if (type === 'list' || type === 'cards') view.columns = live.slice(0, 5).map((f) => f.key);
  if (type === 'metrics') view.metrics = [{ key: 'count', label: 'العدد', aggregate: 'count' }];
  next.views.push(view);
  next.navigation.push({ view: key, icon: type === 'kanban' ? 'kanban' : type === 'calendar' ? 'calendar' : 'list' });
  return { cfg: next, key };
}

export function renameView(cfg: TenantConfig, viewKey: string, label: string): TenantConfig {
  if (!label.trim()) throw new DesignerError('errors.required');
  const next = clone(cfg);
  const view = next.views.find((v) => v.key === viewKey);
  if (!view) throw new DesignerError('designer.errors.notFound');
  view.label = label.trim();
  return next;
}

export function toggleViewHidden(cfg: TenantConfig, viewKey: string): TenantConfig {
  const next = clone(cfg);
  const view = next.views.find((v) => v.key === viewKey);
  if (!view) throw new DesignerError('designer.errors.notFound');
  view.hidden = !view.hidden;
  return next;
}

export function deleteView(cfg: TenantConfig, viewKey: string): TenantConfig {
  const next = clone(cfg);
  const view = next.views.find((v) => v.key === viewKey);
  if (!view) throw new DesignerError('designer.errors.notFound');
  view.deleted_at = now();
  next.navigation = next.navigation.filter((n) => n.view !== viewKey);
  return next;
}

export function restoreView(cfg: TenantConfig, viewKey: string): TenantConfig {
  const next = clone(cfg);
  const view = next.views.find((v) => v.key === viewKey);
  if (!view) throw new DesignerError('designer.errors.notFound');
  delete view.deleted_at;
  if (!next.navigation.some((n) => n.view === viewKey)) next.navigation.push({ view: viewKey, icon: 'list' });
  return next;
}

export function moveNav(cfg: TenantConfig, viewKey: string, toIndex: number): TenantConfig {
  const next = clone(cfg);
  const from = next.navigation.findIndex((n) => n.view === viewKey);
  if (from < 0) throw new DesignerError('designer.errors.notFound');
  const [item] = next.navigation.splice(from, 1);
  next.navigation.splice(Math.max(0, Math.min(toIndex, next.navigation.length)), 0, item as TenantConfig['navigation'][number]);
  return next;
}

export interface BinItem {
  kind: 'field' | 'view';
  key: string;
  entity: string;
  label: string;
  deletedAt: string;
}

export function recycleBin(cfg: TenantConfig): BinItem[] {
  const fields = cfg.entities.flatMap((e) =>
    e.fields.filter((f) => f.deleted_at).map((f) => ({ kind: 'field' as const, key: f.key, entity: e.key, label: f.label, deletedAt: f.deleted_at as string })),
  );
  const views = cfg.views.filter((v) => v.deleted_at).map((v) => ({ kind: 'view' as const, key: v.key, entity: v.entity, label: v.label, deletedAt: v.deleted_at as string }));
  return [...fields, ...views].sort((a, b) => b.deletedAt.localeCompare(a.deletedAt));
}

type PosOptions = NonNullable<TenantConfig['pos']>;

/** Cashier options (M7.7a). At least one payment method must stay visible. */
export function setPos(cfg: TenantConfig, patch: Partial<PosOptions>): TenantConfig {
  if (patch.payment_methods && patch.payment_methods.length === 0) throw new DesignerError('designer.pos.needOneMethod');
  const next = clone(cfg);
  next.pos = { ...next.pos, ...patch };
  return next;
}

/** Moves a category starting from the order the cashier shows now (keyboard and buttons, PRD 9.4). */
export function moveCategory(cfg: TenantConfig, shown: string[], id: string, toIndex: number): TenantConfig {
  const order = shown.filter((c) => c !== id);
  order.splice(Math.max(0, Math.min(toIndex, order.length)), 0, id);
  return setPos(cfg, { category_order: order });
}

type ReceiptOptions = NonNullable<TenantConfig['receipt']>;
const REVIEW_URL = /^https:\/\/[^ <>"]+$/;

/** Receipt options (M7.7b). Empty texts are removed; the review link must be https. */
export function setReceipt(cfg: TenantConfig, patch: Partial<ReceiptOptions>): TenantConfig {
  const next = clone(cfg);
  const receipt: ReceiptOptions = { ...next.receipt, ...patch };
  for (const key of ['footer', 'review_url'] as const) {
    if (!receipt[key]?.trim()) delete receipt[key]; // kept as typed, so spaces between words survive
  }
  if (receipt.review_url && !REVIEW_URL.test(receipt.review_url)) throw new DesignerError('designer.receipt.badUrl');
  next.receipt = receipt;
  return next;
}

type StorefrontOptions = NonNullable<TenantConfig['storefront']>;

/** Public menu options (M7.7c). The colour is kept as chosen; contrast correction happens where it is shown. */
export function setStorefront(cfg: TenantConfig, patch: Partial<StorefrontOptions>): TenantConfig {
  const brand = patch.brand_color;
  if (brand !== undefined && !/^#[0-9A-Fa-f]{6}$/.test(brand)) throw new DesignerError('designer.menu.badColor');
  const next = clone(cfg);
  next.storefront = { ...next.storefront, ...patch, ...(brand ? { brand_color: brand.toUpperCase() } : {}) };
  return next;
}

export function moveMenuSection(cfg: TenantConfig, shown: string[], id: string, toIndex: number): TenantConfig {
  const order = shown.filter((c) => c !== id);
  order.splice(Math.max(0, Math.min(toIndex, order.length)), 0, id);
  return setStorefront(cfg, { section_order: order });
}

export type HomeMetricKey = 'sales_today' | 'compare_yesterday' | 'top_products' | 'low_stock';
/** Default home metrics and order (same as the server's HOME_DEFAULT). */
export const HOME_METRICS: HomeMetricKey[] = ['sales_today', 'compare_yesterday', 'top_products', 'low_stock'];

function shownMetrics(cfg: TenantConfig): HomeMetricKey[] {
  const m = cfg.home?.metrics as HomeMetricKey[] | undefined;
  return m?.length ? [...m] : [...HOME_METRICS];
}

function withMetrics(cfg: TenantConfig, metrics: HomeMetricKey[]): TenantConfig {
  const next = clone(cfg);
  next.home = { ...next.home, metrics: metrics as NonNullable<TenantConfig['home']>['metrics'] }; // generated type is a fixed-length tuple
  return next;
}

/** Shows or hides a home metric (M7.7d); a shown metric is added at the end. */
export function toggleMetric(cfg: TenantConfig, key: HomeMetricKey, on: boolean): TenantConfig {
  const current = shownMetrics(cfg).filter((k) => k !== key);
  return withMetrics(cfg, on ? [...current, key] : current);
}

export function moveMetric(cfg: TenantConfig, key: HomeMetricKey, toIndex: number): TenantConfig {
  const order = shownMetrics(cfg).filter((k) => k !== key);
  order.splice(Math.max(0, Math.min(toIndex, order.length)), 0, key);
  return withMetrics(cfg, order);
}

type ModuleKey = TenantConfig['modules'][number];

/** Turns a whole module on or off (M7.7e). */
export function toggleModule(cfg: TenantConfig, key: ModuleKey, on: boolean): TenantConfig {
  const has = cfg.modules.includes(key);
  if (has === on) return cfg;
  const next = clone(cfg);
  next.modules = on ? [...next.modules, key] : next.modules.filter((m) => m !== key);
  return next;
}

/** One ready-made screen from templates/gallery.json (M7.7f). */
export interface GalleryItem {
  id: string;
  title: string;
  summary: string;
  entity: Entity;
  views: Omit<View, 'entity'>[];
}

/** The shop already has this ready-made screen (as built at sign-up, or an added copy). */
export function galleryItemAdded(cfg: TenantConfig, item: GalleryItem): boolean {
  // Copies are keyed `${key}_` + newKey's random part.
  const own = new RegExp(`^${item.entity.key}(_[a-z0-9]{1,6})?$`);
  const entities = new Set(cfg.entities.filter((e) => !e.deleted_at && own.test(e.key)).map((e) => e.key));
  const screens = new Set(item.views.filter((v) => v.type !== 'form').map((v) => v.type));
  return cfg.views.some((v) => !v.deleted_at && entities.has(v.entity) && screens.has(v.type));
}

/** Adds a ready-made screen to the draft: its entity, screens and menu links, with fresh keys
 * when the gallery keys are taken (the same item can be added twice). */
export function addFromGallery(cfg: TenantConfig, item: GalleryItem): TenantConfig {
  const next = clone(cfg);
  const liveViews = next.views.filter((v) => !v.deleted_at).length;
  if (liveViews + item.views.length > 40 || next.entities.length >= 50) throw new DesignerError('designer.errors.limit');
  const entityKeys = next.entities.map((e) => e.key);
  const entityKey = entityKeys.includes(item.entity.key) ? newKey(item.entity.key, entityKeys) : item.entity.key;
  next.entities.push({ ...clone(item.entity), key: entityKey });
  for (const view of item.views) {
    const viewKeys = next.views.map((v) => v.key);
    const key = viewKeys.includes(view.key) ? newKey(view.key, viewKeys) : view.key;
    next.views.push({ ...clone(view), key, entity: entityKey } as View);
    if (view.type !== 'form') next.navigation.push({ view: key, icon: view.type === 'kanban' ? 'kanban' : view.type === 'calendar' ? 'calendar' : 'list' });
  }
  return next;
}
