/**
 * Generic view components drawn from config (PRD 9.6): list, form, stage board (kanban),
 * calendar, card grid, metrics board. They render data they are given; data fetching and
 * saving live in ViewPage so these stay pure and testable.
 */
import { CaretLeft, CaretRight } from '@phosphor-icons/react';
import type { Entity, Field, View } from '@riwaq/config-schema';
import { Button, Card, Chip, EmptyState, Money } from '@riwaq/ui';
import { useMemo, useState, type FormEvent, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { FieldDisplay, FieldInput, type RecordData } from './fields';

export interface Row {
  id: string;
  data: RecordData;
  /** Products only. */
  category?: string | null;
  available?: boolean;
  by_weight?: boolean;
  is_sample?: boolean;
  /** Board items paid at the cashier (M9.2). */
  paid?: boolean;
  /** Items with a deposit (M9.3): collected so far and what is left. */
  paid_amount?: number;
  balance?: number;
}

function partAmount(entity: Entity, row: Row): number | undefined {
  const part = payPart(entity, row);
  if (!entity.payment || !part || part === 'all') return undefined;
  return part === 'deposit' ? Number(row.data[entity.payment.deposit_field] ?? 0) : (row.balance ?? 0);
}

/** What «دفع» collects for a board item: everything (M9.2), or «العربون» then «المتبقي» (M9.3). */
function payPart(entity: Entity, row: Row): 'all' | 'deposit' | 'remaining' | null {
  if (row.paid) return null;
  if (!entity.payment) return 'all';
  const deposit = Number(row.data[entity.payment.deposit_field] ?? 0);
  return deposit > 0 && (row.paid_amount ?? 0) === 0 ? 'deposit' : 'remaining';
}

/** Opens an item for editing; missing when the person may only look. */
type HrefFor = ((row: Row) => string) | undefined;

function TitleLink({ href, children }: { href?: string; children: ReactNode }) {
  return href ? <Link to={href} className="font-medium text-primary underline underline-offset-4">{children}</Link> : <>{children}</>;
}

export function liveFields(entity: Entity): Field[] {
  return entity.fields.filter((f) => !f.deleted_at && !f.hidden);
}

function pick(entity: Entity, keys: string[] | undefined): Field[] {
  const fields = liveFields(entity);
  if (!keys?.length) return fields.slice(0, 5);
  return keys.map((k) => fields.find((f) => f.key === k)).filter((f): f is Field => Boolean(f));
}

function titleOf(entity: Entity, row: Row): string {
  const key = entity.title_field ?? liveFields(entity)[0]?.key;
  const value = key ? row.data[key] : undefined;
  return value == null || value === '' ? '—' : String(value);
}

/* --------------------------------------------------------------------------- list */

export function EntityList({ entity, view, rows, hrefFor }: { entity: Entity; view: View; rows: Row[]; hrefFor?: HrefFor }) {
  const { t } = useTranslation();
  const columns = pick(entity, view.columns);
  if (rows.length === 0) return <EmptyState text={t('renderer.noItems')} />;
  return (
    // On phones each row becomes a small card (label beside value): nothing is cut off sideways.
    // Explicit roles keep the table meaning for screen readers when CSS changes the display.
    <div role="region" aria-label={view.label} tabIndex={0} className="overflow-x-auto rounded-card border border-border bg-surface">
      <table role="table" className="w-full border-collapse text-start text-sm max-md:block">
        <caption className="sr-only">{view.label}</caption>
        <thead role="rowgroup" className="bg-surface-2 text-text-muted max-md:sr-only">
          <tr role="row">
            {columns.map((f) => (
              <th key={f.key} role="columnheader" scope="col" className="px-4 py-3 text-start font-medium">{f.label}</th>
            ))}
          </tr>
        </thead>
        <tbody role="rowgroup" className="max-md:block">
          {rows.map((row) => (
            <tr key={row.id} role="row" className="border-t border-border max-md:flex max-md:flex-col max-md:gap-2 max-md:px-4 max-md:py-3">
              {columns.map((f, i) => (
                <td key={f.key} role="cell" className={`px-4 py-3 text-text wrap-break-word max-md:justify-between max-md:gap-4 max-md:p-0 ${row.data[f.key] == null || row.data[f.key] === '' ? 'max-md:hidden' : 'max-md:flex'}`}>
                  <span aria-hidden className="shrink-0 text-text-muted md:hidden">{f.label}</span>
                  {i === 0 && hrefFor ? (
                    <TitleLink href={hrefFor(row)}>{String(row.data[f.key] ?? '') || titleOf(entity, row)}</TitleLink>
                  ) : (
                    <span><FieldDisplay field={f} value={row.data[f.key]} /></span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* --------------------------------------------------------------------------- form */

export function EntityForm({
  entity, view, initial, onSubmit, errors = {}, busy = false, relationOptions = {}, collapsed = [], extra, preview = false,
}: {
  entity: Entity;
  view: View;
  initial?: RecordData;
  onSubmit: (data: RecordData) => void;
  errors?: Record<string, string>;
  busy?: boolean;
  relationOptions?: Record<string, { value: string; label: string }[]>;
  /** Section keys shown folded (rarely needed fields). */
  collapsed?: string[];
  /** Inputs that are not designer fields (e.g. a product's category), shown after the first section. */
  extra?: ReactNode;
  /** Shows the fields only (designer preview): nothing to save. */
  preview?: boolean;
}) {
  const { t } = useTranslation();
  const [data, setData] = useState<RecordData>(() => {
    const start: RecordData = { ...initial };
    for (const f of liveFields(entity)) if (start[f.key] === undefined && f.default !== undefined) start[f.key] = f.default;
    return start;
  });
  const sections = view.sections?.length
    ? view.sections.map((s) => ({ key: s.key, label: s.label, fields: pick(entity, s.fields) }))
    : [{ key: 'all', label: view.label, fields: liveFields(entity) }];

  function submit(e: FormEvent) {
    e.preventDefault();
    onSubmit(data);
  }

  return (
    <form noValidate onSubmit={submit} inert={preview} className="flex flex-col gap-6">
      {sections.map((section, index) => {
        const grid = (
          <div className="grid gap-4 sm:grid-cols-2">
            {section.fields.map((f) => (
              <div key={f.key} className={f.type === 'long_text' || f.type === 'measurements' ? 'sm:col-span-2' : ''}>
                <FieldInput
                  field={f}
                  value={data[f.key]}
                  error={errors[f.key]}
                  relationOptions={relationOptions[f.key]}
                  onChange={(v) => setData((d) => ({ ...d, [f.key]: v }))}
                />
              </div>
            ))}
          </div>
        );
        const folded = collapsed.includes(section.key);
        return (
          <div key={section.key} className="flex flex-col gap-6">
            {folded ? (
              // Opens by itself when one of its fields has an error, so the message is never hidden.
              <details open={section.fields.some((f) => errors[f.key]) || undefined} className="rounded-card border border-border p-4">
                <summary className="min-h-11 cursor-pointer content-center font-medium text-text">{section.label}</summary>
                <div className="pt-4">{grid}</div>
              </details>
            ) : (
              <fieldset className="flex flex-col gap-4">
                <legend className="mb-2 text-lg font-semibold text-text">{section.label}</legend>
                {grid}
              </fieldset>
            )}
            {index === 0 ? extra : null}
          </div>
        );
      })}
      {preview ? null : (
        <div>
          <Button type="submit" size="lg" loading={busy}>{t('renderer.save')}</Button>
        </div>
      )}
    </form>
  );
}

/* ------------------------------------------------------------------ stage board */

export function KanbanBoard({
  entity, view, rows, onMove, hrefFor,
}: { entity: Entity; view: View; rows: Row[]; onMove?: (row: Row, stage: string) => void; hrefFor?: HrefFor }) {
  const { t } = useTranslation();
  const stageField = liveFields(entity).find((f) => f.key === view.stage_field);
  const stages = stageField?.options ?? [];
  const titleKey = entity.title_field ?? liveFields(entity)[0]?.key;
  // Preview lines: not the stage (it's the column) and not the title (already shown).
  const preview = pick(entity, undefined)
    .filter((f) => f.key !== stageField?.key && f.key !== titleKey)
    .slice(0, 2);
  return (
    // Scrollable regions must be keyboard-focusable and labeled (axe scrollable-region-focusable).
    <div role="region" aria-label={view.label} tabIndex={0} className="flex gap-4 overflow-x-auto pb-2">
      {stages.map((stage, index) => {
        const items = rows.filter((r) => r.data[stageField?.key ?? ''] === stage.value);
        const next = stages[index + 1];
        const prev = stages[index - 1];
        return (
          <section key={stage.value} aria-label={stage.label} className="flex w-72 shrink-0 flex-col gap-3 rounded-card bg-surface-2 p-3">
            <header className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-text">{stage.label}</h3>
              <span className="text-sm text-text-muted">{t('renderer.stageCount', { count: items.length })}</span>
            </header>
            {items.length === 0 ? <p className="text-sm text-text-muted">{t('renderer.noStage')}</p> : null}
            <ul className="flex flex-col gap-2">
              {items.map((row) => (
                <li key={row.id}>
                  <Card className="flex flex-col gap-2 p-3">
                    <p className="font-medium text-text wrap-break-word"><TitleLink href={hrefFor?.(row)}>{titleOf(entity, row)}</TitleLink></p>
                    {preview.map((f) => (
                      <p key={f.key} className="text-sm text-text-muted"><FieldDisplay field={f} value={row.data[f.key]} /></p>
                    ))}
                    {view.payable && row.paid ? <Chip tone="success">{t('renderer.paid')}</Chip> : null}
                    {view.payable && entity.payment && !row.paid && (row.paid_amount ?? 0) > 0 ? (
                      <p className="text-sm text-text">{t('renderer.balance')} <Money halalas={row.balance ?? 0} /></p>
                    ) : null}
                    {/* Buttons, not drag-only: every move works with keyboard and screen readers.
                        Without onMove (the waiting-area screen) the board only shows. */}
                    {onMove ? <div className="flex flex-wrap gap-2">
                      {view.payable && payPart(entity, row) ? (
                        <Link to="/pos" state={{ payFor: { id: row.id, title: titleOf(entity, row), part: payPart(entity, row), amount: partAmount(entity, row) } }}
                          className="inline-flex min-h-11 items-center rounded-button border border-border-input px-4 font-medium text-primary">
                          {t(`renderer.payPart.${payPart(entity, row)}`)}
                        </Link>
                      ) : null}
                      {prev && onMove ? (
                        <Button variant="secondary" onClick={() => onMove(row, prev.value)}
                          icon={<CaretRight aria-hidden className="size-4 rtl:-scale-x-100" />}>
                          {t('renderer.moveTo', { stage: prev.label })}
                        </Button>
                      ) : null}
                      {next && onMove ? (
                        <Button onClick={() => onMove(row, next.value)}
                          icon={<CaretLeft aria-hidden className="size-4 rtl:-scale-x-100" />}>
                          {t('renderer.moveTo', { stage: next.label })}
                        </Button>
                      ) : null}
                    </div> : null}
                  </Card>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

/* ----------------------------------------------------------------------- calendar */

const WEEKDAYS = new Intl.DateTimeFormat('ar-SA-u-nu-latn', { weekday: 'short', timeZone: 'Asia/Riyadh' });
const MONTH = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { month: 'long', year: 'numeric', timeZone: 'Asia/Riyadh' });

const DAY_NAME = new Intl.DateTimeFormat('ar-SA-u-nu-latn', { weekday: 'long', timeZone: 'UTC' });
const DAY_DATE = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const CLOCK = new Intl.DateTimeFormat('ar-SA-u-nu-latn', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Riyadh' });

/** M9.4: the provider's option label (for example «الكرسي 1»). */
function providerLabel(entity: Entity, row: Row): string {
  const key = entity.schedule?.provider_field;
  const value = key ? row.data[key] : undefined;
  const field = liveFields(entity).find((f) => f.key === key);
  return field?.options?.find((o) => o.value === value)?.label ?? (typeof value === 'string' ? value : '');
}

function riyadhDay(iso: string): string {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+03:00`) : new Date(iso);
  return new Date(d.getTime() + 3 * 3600_000).toISOString().slice(0, 10);
}

export function CalendarView({
  entity, view, rows, initialMonth, hrefFor,
}: { entity: Entity; view: View; rows: Row[]; initialMonth?: string; hrefFor?: HrefFor }) {
  const { t } = useTranslation();
  const [month, setMonth] = useState(() => (initialMonth ?? riyadhDay(new Date().toISOString())).slice(0, 7));
  const byDay = useMemo(() => {
    const map = new Map<string, Row[]>();
    for (const row of rows) {
      const v = row.data[view.date_field ?? ''];
      if (typeof v !== 'string') continue;
      const day = riyadhDay(v);
      map.set(day, [...(map.get(day) ?? []), row]);
    }
    if (entity.schedule) {
      const at = (row: Row) => new Date(String(row.data[view.date_field ?? ''])).getTime();
      for (const list of map.values()) list.sort((a, b) => at(a) - at(b));
    }
    return map;
  }, [rows, view.date_field, entity.schedule]);
  const label = (row: Row) => entity.schedule
    ? t('renderer.slot', {
      time: CLOCK.format(new Date(String(row.data[view.date_field ?? '']))),
      provider: providerLabel(entity, row),
      title: titleOf(entity, row),
    })
    : titleOf(entity, row);

  const [y, m] = month.split('-').map(Number) as [number, number];
  const first = new Date(Date.UTC(y, m - 1, 1));
  const daysInMonth = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const leading = first.getUTCDay(); // Sunday-first week, as used in Saudi Arabia
  const cells: (string | null)[] = [
    ...Array.from({ length: leading }, () => null),
    ...Array.from({ length: daysInMonth }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`),
  ];
  while (cells.length % 7 !== 0) cells.push(null);
  const weeks = Array.from({ length: cells.length / 7 }, (_, w) => cells.slice(w * 7, w * 7 + 7));
  const shift = (delta: number) => {
    const d = new Date(Date.UTC(y, m - 1 + delta, 1));
    setMonth(d.toISOString().slice(0, 7));
  };

  return (
    <section aria-label={view.label} className="flex flex-col gap-3">
      <header className="flex items-center justify-between">
        <Button variant="ghost" onClick={() => shift(-1)} icon={<CaretRight aria-hidden className="size-4 rtl:-scale-x-100" />}>{t('renderer.prevMonth')}</Button>
        <h3 className="text-lg font-semibold text-text">{MONTH.format(first)}</h3>
        <Button variant="ghost" onClick={() => shift(1)} icon={<CaretLeft aria-hidden className="size-4 rtl:-scale-x-100" />}>{t('renderer.nextMonth')}</Button>
      </header>
      <div role="grid" aria-label={MONTH.format(first)} className="flex flex-col gap-1">
        <div role="row" className="grid grid-cols-7 gap-1">
          {Array.from({ length: 7 }, (_, i) => (
            <div key={i} role="columnheader" className="py-1 text-center text-sm text-text-muted max-md:text-xs">
              {WEEKDAYS.format(new Date(Date.UTC(2026, 10, 15 + i, 12))).replace(/^ال/, '')}
            </div>
          ))}
        </div>
        {weeks.map((week, w) => (
          <div key={w} role="row" className="grid grid-cols-7 gap-1">
            {week.map((day, i) => (
              <div key={day ?? `pad-${w}-${i}`} role="gridcell" className="min-h-20 rounded-field border border-border bg-surface p-1">
                {day ? (
                  <>
                    <span className="tabular text-sm text-text-muted">{Number(day.slice(8))}</span>
                    <ul className="flex flex-col gap-1 max-md:hidden">
                      {(byDay.get(day) ?? []).map((row) => (
                        <li key={row.id} className="rounded-field bg-primary-tint px-1 text-xs text-primary wrap-break-word"><TitleLink href={hrefFor?.(row)}>{label(row)}</TitleLink></li>
                      ))}
                    </ul>
                    {byDay.get(day)?.length ? (
                      // Phones: day cells are too narrow for names; the count here, the list below.
                      <span aria-label={t('renderer.dayCount', { count: byDay.get(day)!.length })}
                        className="tabular mt-1 flex size-6 items-center justify-center rounded-full bg-primary-tint text-xs text-primary md:hidden">
                        {byDay.get(day)!.length}
                      </span>
                    ) : null}
                  </>
                ) : null}
              </div>
            ))}
          </div>
        ))}
      </div>
      <section aria-label={t('renderer.monthAgenda')} className="flex flex-col gap-3 md:hidden">
        {cells.filter((d): d is string => !!d && !!byDay.get(d)?.length).map((d) => {
          const noon = new Date(`${d}T12:00:00Z`);
          return (
            <div key={d} className="flex flex-col gap-1">
              <h4 className="text-sm font-semibold text-text">{t('renderer.dayTitle', { weekday: DAY_NAME.format(noon), date: DAY_DATE.format(noon) })}</h4>
              <ul className="flex flex-col gap-1">
                {byDay.get(d)!.map((row) => (
                  <li key={row.id} className="rounded-field bg-primary-tint px-3 py-2 text-sm text-primary wrap-break-word"><TitleLink href={hrefFor?.(row)}>{label(row)}</TitleLink></li>
                ))}
              </ul>
            </div>
          );
        })}
      </section>
    </section>
  );
}

/* ---------------------------------------------------------------------- card grid */

export function CardGrid({ entity, view, rows, hrefFor }: { entity: Entity; view: View; rows: Row[]; hrefFor?: HrefFor }) {
  const { t } = useTranslation();
  const fields = pick(entity, view.columns);
  if (rows.length === 0) return <EmptyState text={t('renderer.noItems')} />;
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {rows.map((row) => (
        <li key={row.id}>
          <Card className="flex h-full flex-col gap-2">
            <h3 className="text-base font-semibold text-text wrap-break-word"><TitleLink href={hrefFor?.(row)}>{titleOf(entity, row)}</TitleLink></h3>
            <dl className="flex flex-col gap-1">
              {fields.map((f) => (
                <div key={f.key} className="flex justify-between gap-3 text-sm">
                  <dt className="text-text-muted">{f.label}</dt>
                  <dd className="text-text"><FieldDisplay field={f} value={row.data[f.key]} /></dd>
                </div>
              ))}
            </dl>
          </Card>
        </li>
      ))}
    </ul>
  );
}

/* ------------------------------------------------------------------ metrics board */

export function computeMetric(entity: Entity, metric: NonNullable<View['metrics']>[number], rows: Row[]): number {
  if (metric.aggregate === 'count') return rows.length;
  const values = rows.map((r) => r.data[metric.field ?? '']).filter((v): v is number => typeof v === 'number');
  const sum = values.reduce((a, b) => a + b, 0);
  if (metric.aggregate === 'sum') return sum;
  if (values.length === 0) return 0;
  const avg = sum / values.length;
  // Money stays integer halalas; round the average to the nearest halala.
  const field = entity.fields.find((f) => f.key === metric.field);
  return field?.type === 'money' ? Math.round(avg) : Math.round(avg * 100) / 100;
}

export function MetricsBoard({ entity, view, rows }: { entity: Entity; view: View; rows: Row[] }) {
  return (
    <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {(view.metrics ?? []).map((metric) => {
        const value = computeMetric(entity, metric, rows);
        const field = entity.fields.find((f) => f.key === metric.field);
        return (
          // dl may only contain div > dt + dd groups, so the card styling sits on the div.
          <div key={metric.key} className="flex flex-col gap-1 rounded-card border border-border bg-surface p-4 shadow-1">
            <dt className="text-sm text-text-muted">{metric.label}</dt>
            <dd className="font-display text-3xl text-text">
              {field?.type === 'money' && metric.aggregate !== 'count' ? <Money halalas={value} /> : <span className="tabular">{value}</span>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
