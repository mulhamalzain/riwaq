import { Button, Card, EmptyState, ShelfIllustration, Skeleton, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { useRefreshTables, useTables, type DiningTable } from './api';

const COLUMNS = 12;
const ROWS = 8;
const SHAPES = ['square', 'round', 'rect'] as const;

const TONE: Record<DiningTable['status'], string> = {
  free: 'border-border bg-surface',
  busy: 'border-primary bg-primary-tint',
  bill: 'border-warning bg-surface',
};
// A pictogram of the table's shape on the plan (round tables are drawn round).
const SHAPE: Record<DiningTable['shape'], string> = {
  square: 'rounded-card',
  round: 'rounded-full',
  rect: 'rounded-card md:col-span-2',
};

function TableCard({ table, editing, selected, onSelect }: {
  table: DiningTable;
  editing: boolean;
  selected: boolean;
  onSelect: () => void;
}) {
  const { t } = useTranslation();
  const body = (
    <>
      <span className="text-lg font-semibold wrap-break-word">{table.name}</span>
      <span className="flex flex-wrap items-center justify-between gap-x-2 text-sm">
        <span className={table.status === 'bill' ? 'font-medium text-warning' : table.status === 'busy' ? 'font-medium text-primary' : 'text-text-muted'}>
          {t(`tables.status.${table.status}`)}
        </span>
        <span className="text-text-muted">
          {table.seated_minutes === null ? t('tables.seats', { count: table.seats }) : t('kitchen.minutes', { count: table.seated_minutes })}
        </span>
      </span>
    </>
  );
  const box = `flex min-h-24 w-full flex-col justify-between gap-2 border p-3 text-start text-text hover:border-primary ${TONE[table.status]} ${SHAPE[table.shape]}`;
  return editing ? (
    <button type="button" aria-pressed={selected} aria-label={t('tables.plan.pick', { name: table.name })} onClick={onSelect}
      className={`${box} ${selected ? 'outline-2 outline-offset-2 outline-primary' : ''}`}>
      {body}
    </button>
  ) : (
    <Link to={`/pos?table=${table.id}`} className={box}>{body}</Link>
  );
}

/** M10.7: place, shape and seats of the chosen table. */
function TableEditor({ table, x, y, onX, onY, onSaved }: {
  table: DiningTable;
  x: number;
  y: number;
  onX: (v: number) => void;
  onY: (v: number) => void;
  onSaved: (message: string) => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [shape, setShape] = useState<DiningTable['shape']>(table.shape);
  const [seats, setSeats] = useState(String(table.seats));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const seatsNumber = Number(seats);
  const seatsOk = Number.isInteger(seatsNumber) && seatsNumber >= 1 && seatsNumber <= 50;

  async function save() {
    if (!seatsOk) return;
    setBusy(true);
    setError('');
    try {
      await api(`/tables/${table.id}`, { method: 'PATCH', body: { x, y, shape, seats: seatsNumber } });
      await onSaved(t('tables.plan.saved', { name: table.name }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  const select = (label: string, value: number, count: number, onChange: (v: number) => void) => (
    <label className="flex flex-col gap-1 text-sm text-text">
      {label}
      <select value={value + 1} onChange={(e) => onChange(Number(e.target.value) - 1)}
        className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
        {Array.from({ length: count }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}
      </select>
    </label>
  );

  return (
    <section aria-label={t('tables.plan.editor')}>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text wrap-break-word">{table.name}</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {select(t('tables.plan.column'), x, COLUMNS, onX)}
          {select(t('tables.plan.row'), y, ROWS, onY)}
          <label className="flex flex-col gap-1 text-sm text-text">
            {t('tables.plan.shape')}
            <select value={shape} onChange={(e) => setShape(e.target.value as DiningTable['shape'])}
              className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
              {SHAPES.map((s) => <option key={s} value={s}>{t(`tables.plan.shapes.${s}`)}</option>)}
            </select>
          </label>
          <TextField label={t('tables.plan.seats')} inputMode="numeric" dir="ltr" value={seats}
            error={seatsOk ? undefined : t('tables.plan.seatsError')} onChange={(e) => setSeats(e.target.value)} />
        </div>
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
        <Button loading={busy} disabled={!seatsOk} onClick={() => void save()}>{t('tables.plan.save')}</Button>
      </Card>
    </section>
  );
}

/** M10.1 + M10.7 (PRD 13.8): the tables as a plan, state in words and colour (never colour alone). */
export function TablesPage() {
  const { t } = useTranslation();
  const tables = useTables();
  const refresh = useRefreshTables();
  const canArrange = useSession((s) => s.me?.permissions.includes('catalog.edit') ?? false);
  const [editing, setEditing] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [spot, setSpot] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [notice, setNotice] = useState('');
  const sections = new Map<string, DiningTable[]>();
  for (const table of tables.data?.items ?? []) {
    const key = table.section ?? '';
    sections.set(key, [...(sections.get(key) ?? []), table]);
  }
  const selected = tables.data?.items.find((x) => x.id === selectedId) ?? null;

  function choose(table: DiningTable) {
    setSelectedId(table.id);
    setSpot({ x: table.x, y: table.y });
    setNotice('');
  }

  return (
    <main className="flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('tables.title')}</h1>
        {canArrange ? (
          <Button variant={editing ? 'primary' : 'secondary'} onClick={() => { setEditing(!editing); setSelectedId(null); setNotice(''); }}>
            {editing ? t('tables.plan.done') : t('tables.plan.arrange')}
          </Button>
        ) : null}
      </div>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {editing ? <p className="text-sm text-text-muted">{t('tables.plan.hint')}</p> : null}
      {editing && selected ? (
        <TableEditor key={selected.id} table={selected} x={spot.x} y={spot.y}
          onX={(x) => setSpot({ ...spot, x })} onY={(y) => setSpot({ ...spot, y })}
          onSaved={async (message) => { await refresh(); setNotice(message); }} />
      ) : null}
      {tables.isPending ? (
        <div aria-busy="true" className="grid grid-cols-2 gap-3 sm:grid-cols-4"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
      ) : tables.isError ? (
        <p role="status" className="text-text">{tables.error.message}</p>
      ) : sections.size === 0 ? (
        <Card><EmptyState illustration={<ShelfIllustration />} text={t('tables.empty')} /></Card>
      ) : (
        [...sections.entries()].map(([section, list]) => {
          const rows = Math.max(...list.map((x) => x.y)) + 1 + (editing ? 1 : 0);
          const at = new Map(list.map((x) => [`${x.x}:${x.y}`, x]));
          return (
            <section key={section} aria-label={section || t('tables.title')} className="flex flex-col gap-2">
              {section ? <h2 className="text-lg font-semibold text-text">{section}</h2> : null}
              {/* Phones: a list in plan order. Wider screens: the plan itself. */}
              <ul className="grid grid-cols-2 gap-3 md:hidden">
                {[...list].sort((a, b) => a.y - b.y || a.x - b.x).map((table) => (
                  <li key={table.id}>
                    <TableCard table={table} editing={editing} selected={table.id === selectedId} onSelect={() => choose(table)} />
                  </li>
                ))}
              </ul>
              <div className="hidden gap-2 md:grid md:grid-cols-12">
                {Array.from({ length: rows * COLUMNS }, (_, i) => {
                  const x = i % COLUMNS;
                  const y = Math.floor(i / COLUMNS);
                  const table = at.get(`${x}:${y}`);
                  if (table) {
                    return (
                      <div key={table.id} className={table.shape === 'rect' ? 'col-span-2' : ''} style={{ gridColumnStart: x + 1, gridRowStart: y + 1 }}>
                        <TableCard table={table} editing={editing} selected={table.id === selectedId} onSelect={() => choose(table)} />
                      </div>
                    );
                  }
                  return editing && selected ? (
                    <button key={`${x}:${y}`} type="button" style={{ gridColumnStart: x + 1, gridRowStart: y + 1 }}
                      aria-label={t('tables.plan.emptySpot', { column: x + 1, row: y + 1 })}
                      onClick={() => setSpot({ x, y })}
                      className={`min-h-24 rounded-card border border-dashed ${spot.x === x && spot.y === y ? 'border-primary bg-primary-tint' : 'border-border'}`} />
                  ) : null;
                })}
              </div>
            </section>
          );
        })
      )}
    </main>
  );
}
