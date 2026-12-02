import type { TenantConfig } from '@riwaq/config-schema';
import { describe, expect, it } from 'vitest';
import cafe from '../../../../templates/cafe.json';
import gallery from '../../../../templates/gallery.json';
import {
  DesignerError,
  addFromGallery,
  galleryItemAdded,
  addField,
  addView,
  deleteField,
  deleteView,
  duplicateField,
  moveCategory,
  moveMenuSection,
  moveField,
  moveMetric,
  moveNav,
  recycleBin,
  restoreField,
  restoreView,
  setPos,
  setReceipt,
  setStorefront,
  toggleMetric,
  toggleModule,
  toggleFieldHidden,
  updateField,
} from './ops';

const base = cafe.config as unknown as TenantConfig;
const entity = (cfg: TenantConfig, key: string) => cfg.entities.find((e) => e.key === key)!;
const keys = (cfg: TenantConfig, key: string) => entity(cfg, key).fields.filter((f) => !f.deleted_at).map((f) => f.key);

describe('designer operations', () => {
  it('adds a field with a generated ASCII key and an Arabic label, without mutating', () => {
    const { cfg, key } = addField(base, 'external_order', 'plate_sa', 'رقم اللوحة');
    expect(key).toMatch(/^f_[a-z0-9]{1,8}$/);
    expect(entity(cfg, 'external_order').fields.at(-1)).toMatchObject({ key, label: 'رقم اللوحة', type: 'plate_sa' });
    expect(keys(base, 'external_order')).not.toContain(key);
    const form = cfg.views.find((v) => v.key === 'external_form');
    expect(form?.sections?.at(-1)?.fields).toContain(key);
  });

  it('select fields start with options so they are valid', () => {
    const { cfg, key } = addField(base, 'external_order', 'select', 'الأولوية');
    expect(entity(cfg, 'external_order').fields.find((f) => f.key === key)?.options?.length).toBe(2);
  });

  it('refuses an empty name', () => {
    expect(() => addField(base, 'external_order', 'short_text', '  ')).toThrow(DesignerError);
  });

  it('locked regulatory fields cannot be deleted or retyped, only renamed/hidden', () => {
    expect(() => deleteField(base, 'invoice', 'vat_number')).toThrow(new DesignerError('designer.errors.locked'));
    expect(() => updateField(base, 'invoice', 'vat_number', { type: 'number' })).toThrow(DesignerError);
    const renamed = updateField(base, 'invoice', 'vat_number', { label: 'رقم ضريبة القيمة المضافة' });
    expect(entity(renamed, 'invoice').fields.find((f) => f.key === 'vat_number')?.label).toBe('رقم ضريبة القيمة المضافة');
    const hidden = toggleFieldHidden(base, 'invoice', 'vat_number');
    expect(entity(hidden, 'invoice').fields.find((f) => f.key === 'vat_number')?.hidden).toBe(true);
  });

  it('deleting a field soft-deletes it, removes it from views, and it can be restored', () => {
    const cfg = deleteField(base, 'external_order', 'notes');
    expect(keys(cfg, 'external_order')).not.toContain('notes');
    expect(recycleBin(cfg)).toEqual([expect.objectContaining({ kind: 'field', key: 'notes', label: 'ملاحظات' })]);
    const form = cfg.views.find((v) => v.key === 'external_form')!;
    expect(form.sections?.flatMap((s) => s.fields)).not.toContain('notes');
    expect(keys(restoreField(cfg, 'external_order', 'notes'), 'external_order')).toContain('notes');
  });

  it('deleting the stage field also retires the board that depends on it', () => {
    const cfg = deleteField(base, 'external_order', 'stage');
    expect(cfg.views.find((v) => v.key === 'external_board')?.deleted_at).toBeTruthy();
    expect(cfg.navigation.map((n) => n.view)).not.toContain('external_board');
  });

  it('reorders and duplicates fields', () => {
    const moved = moveField(base, 'external_order', 'notes', 0);
    expect(keys(moved, 'external_order')[0]).toBe('notes');
    const dup = duplicateField(base, 'external_order', 'company', 'اسم الجهة (نسخة)');
    const list = entity(dup, 'external_order').fields;
    expect(list[1]).toMatchObject({ label: 'اسم الجهة (نسخة)', type: 'short_text' });
  });

  it('adds screens with sensible defaults and refuses impossible ones', () => {
    const { cfg, key } = addView(base, 'kanban', 'external_order', 'لوحة التجهيز');
    const view = cfg.views.find((v) => v.key === key)!;
    expect(view.stage_field).toBe('stage');
    expect(cfg.navigation.at(-1)?.view).toBe(key);
    expect(() => addView(base, 'kanban', 'customer', 'لوحة')).toThrow(new DesignerError('designer.errors.kanbanNeedsSelect'));
    expect(() => addView(base, 'calendar', 'product', 'تقويم')).toThrow(new DesignerError('designer.errors.calendarNeedsDate'));
  });

  it('deletes and restores screens, and reorders navigation', () => {
    const cfg = deleteView(base, 'external_calendar');
    expect(cfg.navigation.map((n) => n.view)).not.toContain('external_calendar');
    expect(restoreView(cfg, 'external_calendar').navigation.map((n) => n.view)).toContain('external_calendar');
    const moved = moveNav(base, 'external_board', 0);
    expect(moved.navigation[0]?.view).toBe('external_board');
  });
});

describe('cashier layout operations (M7.7a)', () => {
  it('sets cashier options without mutating and keeps other options', () => {
    const a = setPos(base, { card_size: 'small' });
    const b = setPos(a, { payment_methods: ['cash'] });
    expect(base.pos).toBeUndefined();
    expect(b.pos).toEqual({ card_size: 'small', payment_methods: ['cash'] });
  });

  it('refuses to hide every payment method', () => {
    expect(() => setPos(base, { payment_methods: [] as unknown as ['cash'] })).toThrow(DesignerError);
  });

  it('moves a category, starting from the order shown on the cashier', () => {
    const next = moveCategory(base, ['a', 'b', 'c'], 'c', 0);
    expect(next.pos?.category_order).toEqual(['c', 'a', 'b']);
    expect(moveCategory(next, ['c', 'a', 'b'], 'c', 2).pos?.category_order).toEqual(['a', 'b', 'c']);
  });
});

describe('receipt layout operations (M7.7b)', () => {
  it('sets options and drops empty texts', () => {
    const a = setReceipt(base, { show_branch: false, footer: 'شكرًا لكم' });
    expect(a.receipt).toEqual({ show_branch: false, footer: 'شكرًا لكم' });
    expect(setReceipt(a, { footer: '  ' }).receipt).toEqual({ show_branch: false });
  });

  it('accepts only an https review link', () => {
    expect(setReceipt(base, { review_url: 'https://example.com/r' }).receipt?.review_url).toBe('https://example.com/r');
    expect(() => setReceipt(base, { review_url: 'http://example.com' })).toThrow(DesignerError);
    expect(() => setReceipt(base, { review_url: 'javascript:alert(1)' })).toThrow(DesignerError);
    expect(setReceipt(base, { review_url: '' }).receipt).toEqual({});
  });
});

describe('public menu operations (M7.7c)', () => {
  it('stores the brand colour in upper case and refuses anything that is not #RRGGBB', () => {
    expect(setStorefront(base, { brand_color: '#f5d90a' }).storefront).toEqual({ brand_color: '#F5D90A' });
    expect(() => setStorefront(base, { brand_color: 'red' })).toThrow(DesignerError);
    expect(() => setStorefront(base, { brand_color: '#FFF' })).toThrow(DesignerError);
  });

  it('moves a menu section from the order shown', () => {
    expect(moveMenuSection(base, ['a', 'b', 'c'], 'b', 0).storefront?.section_order).toEqual(['b', 'a', 'c']);
  });
});

describe('home metrics operations (M7.7d)', () => {
  it('starts from all metrics, hides and shows one, and keeps the order', () => {
    const a = toggleMetric(base, 'compare_yesterday', false);
    expect(a.home?.metrics).toEqual(['sales_today', 'top_products', 'low_stock']);
    expect(toggleMetric(a, 'compare_yesterday', true).home?.metrics).toEqual(['sales_today', 'top_products', 'low_stock', 'compare_yesterday']);
  });

  it('moves a metric', () => {
    expect(moveMetric(base, 'low_stock', 0).home?.metrics).toEqual(['low_stock', 'sales_today', 'compare_yesterday', 'top_products']);
  });
});

describe('module operations (M7.7e)', () => {
  it('turns a module off and on without touching the others', () => {
    const off = toggleModule(base, 'pos', false);
    expect(off.modules).not.toContain('pos');
    expect(off.modules.length).toBe(base.modules.length - 1);
    expect(toggleModule(off, 'pos', true).modules).toContain('pos');
    expect(toggleModule(base, 'pos', true).modules).toEqual(base.modules); // already on: unchanged
  });
});

describe('ready-made screens gallery (M7.7f)', () => {
  it('adds the entity, its screens and menu links; adding twice never collides', () => {
    const queue = gallery.items.find((i) => i.id === 'car_queue')!;
    const once = addFromGallery(base, queue as never);
    const twice = addFromGallery(once, queue as never);
    const added = twice.entities.slice(base.entities.length);
    expect(added).toHaveLength(2);
    expect(new Set(added.map((e) => e.key)).size).toBe(2);
    const views = twice.views.slice(base.views.length);
    expect(views).toHaveLength(4);
    expect(new Set(twice.views.map((v) => v.key)).size).toBe(twice.views.length);
    expect(views.every((v) => added.some((e) => e.key === v.entity))).toBe(true);
    // Forms are reached from their list or board, so only non-form screens go in the menu.
    expect(twice.navigation.length - base.navigation.length).toBe(2);
    expect(base.entities).toHaveLength(cafeEntities); // input untouched
  });
});

describe('gallery: what the shop already has (UX-1.13)', () => {
  const queue = gallery.items.find((i) => i.id === 'car_queue')! as never;
  it('is not offered again while its screen is live, and is offered after it is deleted', () => {
    expect(galleryItemAdded(base, queue)).toBe(false);
    const once = addFromGallery(base, queue);
    expect(galleryItemAdded(once, queue)).toBe(true);
    expect(galleryItemAdded(deleteView(once, 'car_board'), queue)).toBe(false);
    // A second copy gets its own keys and still counts.
    const copy = addFromGallery(deleteView(once, 'car_board'), queue);
    expect(galleryItemAdded(copy, queue)).toBe(true);
  });
  it('does not mistake another entity with a longer name for a copy', () => {
    const other = structuredClone(base);
    other.entities.push({ ...other.entities[0]!, key: 'car_visit_notes_archive' });
    expect(galleryItemAdded(other, queue)).toBe(false);
  });
});
const cafeEntities = (cafe.config as unknown as TenantConfig).entities.length;
