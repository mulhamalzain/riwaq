import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { normalizeDigits } from '../lib/digits';

type Kind = 'date' | 'time' | 'datetime';
interface Parts { day: string; month: string; year: string; hour: string; minute: string; half: 'am' | 'pm' }
const HALVES = ['am', 'pm'] as const;
const EMPTY: Parts = { day: '', month: '', year: '', hour: '', minute: '', half: 'am' };

const two = (n: number) => String(n).padStart(2, '0');
const range = (from: number, to: number, step = 1) => Array.from({ length: Math.floor((to - from) / step) + 1 }, (_, i) => from + i * step);
const monthName = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { month: 'long', timeZone: 'UTC' });
const MONTHS = range(1, 12).map((m) => ({ value: two(m), label: monthName.format(Date.UTC(2026, m - 1, 1)) }));
const validYear = (y: string) => /^(19|20|21)\d\d$/.test(y);

function split(kind: Kind, value: string): Parts {
  const [date = '', time = ''] = kind === 'time' ? ['', value] : value.split('T');
  const [year = '', month = '', day = ''] = date.split('-');
  const [h = '', minute = ''] = time.split(':');
  const hour = h === '' ? '' : String(Number(h) % 12 || 12);
  return { day, month, year, hour, minute, half: Number(h) >= 12 ? 'pm' : 'am' };
}

/** The value, or null while a part is missing. A day the month lacks becomes its last day. */
function join(kind: Kind, p: Parts): string | null {
  const last = p.month && validYear(p.year) ? new Date(Date.UTC(Number(p.year), Number(p.month), 0)).getUTCDate() : 31;
  const date = p.day && p.month && validYear(p.year) ? `${p.year}-${p.month}-${two(Math.min(Number(p.day), last))}` : null;
  const time = p.hour && p.minute ? `${two((Number(p.hour) % 12) + (p.half === 'pm' ? 12 : 0))}:${p.minute}` : null;
  if (kind === 'date') return date;
  if (kind === 'time') return time;
  return date && time ? `${date}T${time}` : null;
}

export interface DateInputProps {
  label: string;
  kind: Kind;
  /** 2026-12-01, 10:00 or 2026-12-01T10:00 (Riyadh time); '' when empty. */
  value: string;
  onChange: (value: string | null) => void;
  hint?: string;
  error?: string;
  required?: boolean;
}

/**
 * Date and time in Arabic on every device. The browser's own date box shows «mm/dd/yyyy» and its
 * calendar in the browser's language, which the Arabic rule does not allow.
 */
export function DateInput({ label, kind, value, onChange, hint, error, required }: DateInputProps) {
  const { t } = useTranslation();
  const id = useId();
  const [parts, setParts] = useState<Parts>(() => (value ? split(kind, value) : EMPTY));
  // The value changed from outside (another record, a cleared form): follow it.
  const mine = join(kind, parts);
  if ((value !== '' && value.slice(0, kind === 'datetime' ? 16 : 10) !== mine) || (value === '' && mine !== null)) {
    setParts(value ? split(kind, value) : EMPTY);
  }

  function set(change: Partial<Parts>) {
    const next = { ...parts, ...change };
    const joined = join(kind, next);
    setParts(joined ? split(kind, joined) : next);
    if (joined !== (value || null)) onChange(joined);
  }

  const filled = parts.day || parts.month || parts.year || parts.hour || parts.minute;
  const message = error ?? (filled && mine === null ? t('renderer.dateIncomplete') : undefined);
  const box = `min-h-11 min-w-0 rounded-field border bg-surface px-3 text-base text-text ${error ? 'border-danger' : 'border-border-input'}`;
  const describedBy = [message ? `${id}-error` : '', hint ? `${id}-hint` : ''].filter(Boolean).join(' ') || undefined;
  const select = (name: string, v: string, options: { value: string; label: string }[], pick: (v: string) => void, empty = true) => (
    <select aria-label={name} aria-invalid={Boolean(error)} value={v} onChange={(e) => pick(e.target.value)} className={box}>
      {empty ? <option value="">{name}</option> : null}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
  const minutes = range(0, 55, 5).map(two);
  if (parts.minute && !minutes.includes(parts.minute)) minutes.push(parts.minute);

  return (
    <fieldset aria-describedby={describedBy} className="flex min-w-0 flex-col gap-1">
      <legend className="pb-1 text-sm font-medium text-text">
        {label}
        {required ? <span className="text-danger" aria-hidden>{' *'}</span> : null}
      </legend>
      {kind !== 'time' ? (
        <div className="grid grid-cols-3 gap-2">
          {select(t('renderer.day'), parts.day, range(1, 31).map((d) => ({ value: two(d), label: String(d) })), (day) => set({ day }))}
          {select(t('renderer.month'), parts.month, MONTHS, (month) => set({ month }))}
          <input aria-label={t('renderer.year')} aria-invalid={Boolean(error)} placeholder={t('renderer.year')} inputMode="numeric" maxLength={4}
            value={parts.year} onChange={(e) => set({ year: normalizeDigits(e.target.value).replace(/\D/g, '') })}
            className={`${box} placeholder:text-text-muted`} />
        </div>
      ) : null}
      {kind !== 'date' ? (
        <div className="grid grid-cols-3 gap-2">
          {select(t('renderer.hour'), parts.hour, range(1, 12).map((h) => ({ value: String(h), label: String(h) })), (hour) => set({ hour }))}
          {select(t('renderer.minute'), parts.minute, minutes.sort().map((m) => ({ value: m, label: m })), (minute) => set({ minute }))}
          {select(t('renderer.half'), parts.half, HALVES.map((h) => ({ value: h, label: t(`renderer.${h}`) })),
            (half) => set({ half: half as 'am' | 'pm' }), false)}
        </div>
      ) : null}
      {message ? <p id={`${id}-error`} role={error ? 'alert' : undefined} className={`text-sm ${error ? 'text-danger' : 'text-text-muted'}`}>{message}</p> : null}
      {hint ? <p id={`${id}-hint`} className="text-sm text-text-muted">{hint}</p> : null}
    </fieldset>
  );
}
