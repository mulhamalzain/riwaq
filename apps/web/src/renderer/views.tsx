/**
 * Generic view components drawn from config (PRD 9.6): list, form, stage board (kanban),
 * calendar, card grid, metrics board. They render data they are given; data fetching and
 * saving live in ViewPage so these stay pure and testable.
 */
import { CaretLeft, CaretRight } from '@phosphor-icons/react';
import type { Entity, Field, View } from '@riwaq/config-schema';
import { Button, Card, EmptyState, Money } from '@riwaq/ui';
import { useMemo, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { FieldDisplay, FieldInput, type RecordData } from './fields';

export interface Row {
  id: string;
  data: RecordData;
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

export function EntityList({ entity, view, rows }: { entity: Entity; view: View; rows: Row[] }) {
  const { t } = useTranslation();
  const columns = pick(entity, view.columns);
  if (rows.length === 0) return <EmptyState text={t('renderer.noItems')} />;
  return (
    <div role="region" aria-label={view.label} tabIndex={0} className="overflow-x-auto rounded-card border border-border bg-surface">
      <table className="w-full border-collapse text-start text-sm">
        <caption className="sr-only">{view.label}</caption>
        <thead className="bg-surface-2 text-text-muted">
          <tr>
            {columns.map((f) => (
              <th key={f.key} scope="col" className="px-4 py-3 text-start font-medium">{f.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t border-border">
              {columns.map((f) => (
                <td key={f.key} className="px-4 py-3 text-text">
                  <FieldDisplay field={f} value={row.data[f.key]} />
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
  entity, view, initial, onSubmit, errors = {}, busy = false, relationOptions = {},
}: {
  entity: Entity;
  view: View;
  initial?: RecordData;
  onSubmit: (data: RecordData) => void;
  errors?: Record<string, string>;
  busy?: boolean;
  relationOptions?: Record<string, { value: string; label: string }[]>;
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
    <form noValidate onSubmit={submit} className="flex flex-col gap-6">
      {sections.map((section) => (
        <fieldset key={section.key} className="flex flex-col gap-4">
          <legend className="mb-2 text-lg font-semibold text-text">{section.label}</legend>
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
        </fieldset>
      ))}
      <div>
        <Button type="submit" size="lg" loading={busy}>{t('renderer.save')}</Button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------ stage board */

export function KanbanBoard({
  entity, view, rows, onMove,
}: { entity: Entity; view: View; rows: Row[]; onMove: (row: Row, stage: string) => void }) {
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
                    <p className="font-medium text-text">{titleOf(entity, row)}</p>
                    {preview.map((f) => (
                      <p key={f.key} className="text-sm text-text-muted"><FieldDisplay field={f} value={row.data[f.key]} /></p>
                    ))}
                    {/* Buttons, not drag-only: every move works with keyboard and screen readers. */}
                    <div className="flex flex-wrap gap-2">
                      {prev ? (
                        <Button variant="secondary" onClick={() => onMove(row, prev.value)}
                          icon={<CaretRight aria-hidden className="size-4 rtl:-scale-x-100" />}>
                          {t('renderer.moveTo', { stage: prev.label })}
                        </Button>
                      ) : null}
                      {next ? (
                        <Button onClick={() => onMove(row, next.value)}
                          icon={<CaretLeft aria-hidden className="size-4 rtl:-scale-x-100" />}>
                          {t('renderer.moveTo', { stage: next.label })}
                        </Button>
                      ) : null}
                    </div>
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

function riyadhDay(iso: string): string {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+03:00`) : new Date(iso);
  return new Date(d.getTime() + 3 * 3600_000).toISOString().slice(0, 10);
}

export function CalendarView({
  entity, view, rows, initialMonth,
}: { entity: Entity; view: View; rows: Row[]; initialMonth?: string }) {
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
    return map;
  }, [rows, view.date_field]);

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
            <div key={i} role="columnheader" className="py-1 text-center text-sm text-text-muted">
              {WEEKDAYS.format(new Date(Date.UTC(2026, 10, 15 + i, 12)))}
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
                    <ul className="flex flex-col gap-1">
                      {(byDay.get(day) ?? []).map((row) => (
                        <li key={row.id} className="truncate rounded-field bg-primary-tint px-1 text-xs text-primary">{titleOf(entity, row)}</li>
                      ))}
                    </ul>
                  </>
                ) : null}
              </div>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}

/* ---------------------------------------------------------------------- card grid */

export function CardGrid({ entity, view, rows }: { entity: Entity; view: View; rows: Row[] }) {
  const { t } = useTranslation();
  const fields = pick(entity, view.columns);
  if (rows.length === 0) return <EmptyState text={t('renderer.noItems')} />;
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {rows.map((row) => (
        <li key={row.id}>
          <Card className="flex h-full flex-col gap-2">
            <h3 className="text-base font-semibold text-text">{titleOf(entity, row)}</h3>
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
