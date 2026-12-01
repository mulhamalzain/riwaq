/**
 * One input and one display component per field type (PRD 9.3, 9.6). The renderer never
 * needs new code for a new field: the type decides the widget.
 */
import { Star } from '@phosphor-icons/react';
import type { Field } from '@riwaq/config-schema';
import { Money, SelectField, TextField } from '@riwaq/ui';
import { useId, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import {
  formatDate,
  formatDateTime,
  formatHijri,
  formatTime,
  halalasToInput,
  isoToLocal,
  localToIso,
  parseRiyals,
} from './format';
import { DateInput } from './DateInput';
import { ImageInput, MediaImage } from './media';

export type Value = unknown;
export type RecordData = Record<string, Value>;

const INPUT =
  'min-h-11 w-full rounded-field border bg-surface px-3 text-base text-text disabled:bg-surface-2 disabled:text-text-muted';

function Shell({
  id, field, error, hint, children,
}: { id: string; field: Field; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-text">
        {field.label}
        {field.required ? <span className="text-danger" aria-hidden>{' *'}</span> : null}
      </label>
      {children}
      {error ? <p id={`${id}-error`} role="alert" className="text-sm text-danger">{error}</p> : null}
      {hint ?? field.help ? <p id={`${id}-hint`} className="text-sm text-text-muted">{hint ?? field.help}</p> : null}
    </div>
  );
}

function described(id: string, error?: string, hint?: string | null) {
  return [error ? `${id}-error` : '', hint ? `${id}-hint` : ''].filter(Boolean).join(' ') || undefined;
}

/* ------------------------------------------------------------------------ inputs */

function MoneyInput({ field, value, onChange, error }: InputProps) {
  const id = useId();
  const [text, setText] = useState(typeof value === 'number' ? halalasToInput(value) : '');
  return (
    <Shell id={id} field={field} error={error}>
      <div className="flex items-center gap-2">
        <input
          id={id}
          className={`${INPUT} tabular ${error ? 'border-danger' : 'border-border-input'}`}
          inputMode="decimal"
          dir="ltr"
          required={field.required}
          aria-invalid={Boolean(error)}
          aria-describedby={described(id, error, field.help)}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            onChange(e.target.value.trim() === '' ? null : (parseRiyals(e.target.value) ?? e.target.value));
          }}
        />
      </div>
    </Shell>
  );
}

function SignatureInput({ field, value, onChange, error }: InputProps) {
  const { t } = useTranslation();
  const id = useId();
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);

  function point(e: React.PointerEvent<HTMLCanvasElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }

  return (
    <Shell id={id} field={field} error={error} hint={t('renderer.signatureHint')}>
      <canvas
        id={id}
        ref={canvas}
        width={320}
        height={120}
        role="img"
        aria-label={value ? t('renderer.signed') : field.label}
        className="h-30 w-full max-w-80 touch-none rounded-field border border-border-input bg-surface"
        onPointerDown={(e) => {
          drawing.current = true;
          const ctx = e.currentTarget.getContext('2d');
          const p = point(e);
          ctx?.beginPath();
          ctx?.moveTo(p.x, p.y);
        }}
        onPointerMove={(e) => {
          if (!drawing.current) return;
          const ctx = e.currentTarget.getContext('2d');
          if (!ctx) return;
          const p = point(e);
          ctx.strokeStyle = getComputedStyle(e.currentTarget).color;
          ctx.lineWidth = 2;
          ctx.lineTo(p.x, p.y);
          ctx.stroke();
        }}
        onPointerUp={() => {
          drawing.current = false;
          onChange(canvas.current?.toDataURL('image/png') ?? null);
        }}
      />
      <button
        type="button"
        className="self-start text-sm text-primary underline"
        onClick={() => {
          const c = canvas.current;
          c?.getContext('2d')?.clearRect(0, 0, c.width, c.height);
          onChange(null);
        }}
      >
        {t('renderer.signatureClear')}
      </button>
    </Shell>
  );
}

function RatingInput({ field, value, onChange, error }: InputProps) {
  const { t } = useTranslation();
  const current = typeof value === 'number' ? value : 0;
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="text-sm font-medium text-text">{field.label}</legend>
      <div role="radiogroup" aria-label={field.label} className="flex gap-1">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={current === n}
            aria-label={t('renderer.ratingLabel', { value: n })}
            className="inline-flex size-11 items-center justify-center rounded-button text-accent hover:bg-surface-2"
            onClick={() => onChange(n)}
          >
            <Star aria-hidden weight={n <= current ? 'fill' : 'regular'} className="size-6" />
          </button>
        ))}
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
    </fieldset>
  );
}

function MultiSelectInput({ field, value, onChange, error }: InputProps) {
  const selected = new Set(Array.isArray(value) ? (value as string[]) : []);
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="text-sm font-medium text-text">{field.label}</legend>
      <div className="flex flex-wrap gap-3">
        {(field.options ?? []).map((o) => (
          <label key={o.value} className="inline-flex min-h-11 items-center gap-2 text-base text-text">
            <input
              type="checkbox"
              className="size-5 accent-primary"
              checked={selected.has(o.value)}
              onChange={(e) => {
                const next = new Set(selected);
                if (e.target.checked) next.add(o.value);
                else next.delete(o.value);
                onChange([...next]);
              }}
            />
            {o.label}
          </label>
        ))}
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
    </fieldset>
  );
}

function MeasurementsInput({ field, value, onChange, error }: InputProps) {
  const current = (value && typeof value === 'object' ? value : {}) as Record<string, number>;
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="text-sm font-medium text-text">{field.label}</legend>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {(field.measurement_parts ?? []).map((part) => (
          <TextField
            key={part.value}
            label={part.label}
            inputMode="decimal"
            dir="ltr"
            value={current[part.value] ?? ''}
            onChange={(e) => {
              const n = Number(e.target.value);
              const next = { ...current };
              if (e.target.value === '' || Number.isNaN(n)) delete next[part.value];
              else next[part.value] = n;
              onChange(next);
            }}
          />
        ))}
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
    </fieldset>
  );
}

export interface InputProps {
  field: Field;
  value: Value;
  onChange: (value: Value) => void;
  error?: string;
  /** Options for relation fields: records of the target entity. */
  relationOptions?: { value: string; label: string }[];
}

export function FieldInput(props: InputProps) {
  const { t } = useTranslation();
  const { field, value, onChange, error } = props;
  const str = typeof value === 'string' ? value : value == null ? '' : String(value);
  const text = (type: string, extra: Record<string, unknown> = {}) => (
    <TextField
      label={field.label}
      hint={field.help}
      error={error}
      required={field.required}
      type={type}
      value={str}
      maxLength={field.max_length}
      onChange={(e) => onChange(e.target.value === '' ? null : e.target.value)}
      {...extra}
    />
  );

  switch (field.type) {
    case 'short_text':
      return text('text');
    case 'phone':
      return text('tel', { inputMode: 'tel', dir: 'ltr', autoComplete: 'tel' });
    case 'email':
      return text('email', { dir: 'ltr', autoComplete: 'email' });
    case 'plate_sa':
      return text('text', { autoCapitalize: 'off' });
    case 'image':
      return <ImageInput label={field.label} value={value} error={error} onChange={onChange} />;
    case 'file':
      return text('url', { dir: 'ltr', hint: t('renderer.fileHint') });
    case 'location':
      return text('text', { hint: field.help ?? t('renderer.locationHint') });
    case 'date':
      return <DateInput kind="date" label={field.label} hint={field.help} error={error} required={field.required} value={str} onChange={onChange} />;
    case 'time':
      return <DateInput kind="time" label={field.label} hint={field.help} error={error} required={field.required} value={str} onChange={onChange} />;
    case 'datetime':
      return (
        <DateInput
          kind="datetime"
          label={field.label}
          hint={field.help}
          error={error}
          required={field.required}
          value={isoToLocal(str)}
          onChange={(v) => onChange(v ? localToIso(v) : null)}
        />
      );
    case 'number':
    case 'percent':
      return (
        <TextField
          label={field.label}
          hint={field.help}
          error={error}
          required={field.required}
          inputMode="decimal"
          dir="ltr"
          value={str}
          onChange={(e) => {
            const raw = e.target.value;
            onChange(raw === '' ? null : Number.isNaN(Number(raw)) ? raw : Number(raw));
          }}
        />
      );
    case 'money':
      return <MoneyInput {...props} />;
    case 'long_text': {
      return <LongText {...props} />;
    }
    case 'select':
      return (
        <SelectField
          label={field.label}
          placeholder={t('renderer.choose')}
          error={error}
          required={field.required}
          groups={[{ label: field.label, options: (field.options ?? []).map((o) => ({ value: o.value, label: o.label })) }]}
          value={str}
          onChange={(e) => onChange(e.target.value || null)}
        />
      );
    case 'relation':
      return (
        <SelectField
          label={field.label}
          placeholder={t('renderer.choose')}
          error={error}
          required={field.required}
          groups={[{ label: field.label, options: props.relationOptions ?? [] }]}
          value={str}
          onChange={(e) => onChange(e.target.value || null)}
        />
      );
    case 'multiselect':
      return <MultiSelectInput {...props} />;
    case 'boolean':
      return (
        <label className="inline-flex min-h-11 items-center gap-3 text-base text-text">
          <input type="checkbox" className="size-5 accent-primary" checked={value === true}
            onChange={(e) => onChange(e.target.checked)} />
          {field.label}
        </label>
      );
    case 'rating':
      return <RatingInput {...props} />;
    case 'color':
      return <ColorInput {...props} />;
    case 'signature':
      return <SignatureInput {...props} />;
    case 'measurements':
      return <MeasurementsInput {...props} />;
  }
}

function LongText({ field, value, onChange, error }: InputProps) {
  const id = useId();
  return (
    <Shell id={id} field={field} error={error}>
      <textarea
        id={id}
        rows={4}
        className={`${INPUT} py-2 ${error ? 'border-danger' : 'border-border-input'}`}
        maxLength={field.max_length ?? 5000}
        required={field.required}
        aria-invalid={Boolean(error)}
        aria-describedby={described(id, error, field.help)}
        value={typeof value === 'string' ? value : ''}
        onChange={(e) => onChange(e.target.value === '' ? null : e.target.value)}
      />
    </Shell>
  );
}

function ColorInput({ field, value, onChange, error }: InputProps) {
  const id = useId();
  // Default to the brand primary token (no raw colors in code, PRD 6.3).
  const [fallback] = useState(
    () => getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || 'currentColor',
  );
  const color = typeof value === 'string' ? value : fallback;
  return (
    <Shell id={id} field={field} error={error}>
      <input id={id} type="color" className="h-11 w-20 rounded-field border border-border-input bg-surface"
        value={color} onChange={(e) => onChange(e.target.value.toUpperCase())} />
    </Shell>
  );
}

/* ---------------------------------------------------------------------- displays */

export function FieldDisplay({ field, value, detailed = false }: { field: Field; value: Value; detailed?: boolean }) {
  const { t } = useTranslation();
  if (value === null || value === undefined || value === '' || (Array.isArray(value) && value.length === 0)) {
    return <span className="text-text-muted">{t('renderer.empty')}</span>;
  }
  const label = (v: unknown) => field.options?.find((o) => o.value === v)?.label ?? String(v);
  switch (field.type) {
    case 'money':
      return typeof value === 'number' ? <Money halalas={value} /> : <span>{String(value)}</span>;
    case 'percent':
      return <span className="tabular" dir="ltr">{`${String(value)}%`}</span>;
    case 'number':
      return <span className="tabular">{String(value)}</span>;
    case 'date':
      return detailed ? (
        <span className="flex flex-col"><span className="tabular">{formatDate(String(value))}</span>
          <span className="text-sm text-text-muted">{formatHijri(String(value))}</span></span>
      ) : <span className="tabular">{formatDate(String(value))}</span>;
    case 'datetime':
      return detailed ? (
        <span className="flex flex-col"><span className="tabular">{formatDateTime(String(value))}</span>
          <span className="text-sm text-text-muted">{formatHijri(String(value))}</span></span>
      ) : <span className="tabular">{formatDateTime(String(value))}</span>;
    case 'time':
      return <span className="tabular">{formatTime(String(value))}</span>;
    case 'select':
      return <span>{label(value)}</span>;
    case 'multiselect':
      return <span>{(value as unknown[]).map(label).join(t('renderer.listSeparator'))}</span>;
    case 'boolean':
      return <span>{value ? t('renderer.yes') : t('renderer.no')}</span>;
    case 'rating':
      return <span aria-label={t('renderer.ratingLabel', { value })}>{t('renderer.rating', { value })}</span>;
    case 'color':
      return (
        <span className="inline-flex items-center gap-2">
          <span aria-hidden className="size-4 rounded-full border border-border" style={{ background: String(value) }} />
          <span dir="ltr" className="tabular">{String(value)}</span>
        </span>
      );
    case 'phone':
    case 'email':
      return <span dir="ltr">{String(value)}</span>;
    case 'image':
      return <MediaImage id={value} alt={t('renderer.imageAlt', { label: field.label })} className="h-16 w-16 rounded-field object-cover" />;
    case 'signature':
      return <span>{t('renderer.signed')}</span>;
    case 'location':
      return typeof value === 'object' ? (
        <span dir="ltr" className="tabular">{`${(value as { lat: number }).lat}, ${(value as { lng: number }).lng}`}</span>
      ) : <span>{String(value)}</span>;
    case 'measurements': {
      const parts = field.measurement_parts ?? [];
      const v = value as Record<string, number>;
      return (
        <span className="flex flex-wrap gap-x-3">
          {parts.filter((p) => v[p.value] !== undefined).map((p) => (
            <span key={p.value}>{`${p.label}: `}<span className="tabular">{v[p.value]}</span></span>
          ))}
        </span>
      );
    }
    default:
      return <span>{String(value)}</span>;
  }
}
