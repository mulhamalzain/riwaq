/**
 * @riwaq/ui — the only component library (PRD 6.6). Every color, radius, shadow and
 * duration comes from tokens via the Tailwind theme. Components take their visible text
 * as props so apps supply it from ar.json; the few fixed strings live in strings.ts.
 */
import * as RadixDialog from '@radix-ui/react-dialog';
import { CircleNotch } from '@phosphor-icons/react';
import * as React from 'react';
import {
  forwardRef,
  useId,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactElement,
  type ReactNode,
} from 'react';
import { STRINGS } from './strings';

function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}

const PRESS = 'transition-[background-color,transform] duration-[var(--dur-press)] ease-riwaq active:scale-[.98]';

/* ---------------------------------- Button --------------------------------- */

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
export type ButtonSize = 'md' | 'lg' | 'pos';

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-primary text-on-primary hover:bg-primary-pressed active:bg-primary-pressed',
  secondary: 'bg-surface text-text border border-border-input hover:bg-surface-2',
  ghost: 'bg-transparent text-primary hover:bg-primary-tint',
  danger: 'bg-danger text-on-primary hover:opacity-90',
};

const SIZES: Record<ButtonSize, string> = {
  md: 'min-h-11 px-4 text-base',
  lg: 'min-h-12 px-6 text-lg',
  pos: 'min-h-14 px-6 text-lg',
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  icon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', loading = false, icon, disabled, className, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-button py-1 wrap-break-word font-medium select-none',
        'disabled:cursor-not-allowed disabled:opacity-50',
        PRESS,
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
      {...rest}
    >
      {loading ? <CircleNotch aria-hidden className="size-5 animate-spin" /> : icon}
      {children}
    </button>
  );
});

/* -------------------------------- IconButton ------------------------------- */

export interface IconButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  /** Required: icon-only buttons need an Arabic accessible name. */
  label: string;
  icon: ReactNode;
}

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, icon, className, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      aria-label={label}
      title={label}
      className={cx(
        'inline-flex size-11 items-center justify-center rounded-button text-text hover:bg-surface-2',
        PRESS,
        className,
      )}
      {...rest}
    >
      {icon}
    </button>
  );
});

/* -------------------------------- TextField -------------------------------- */

export interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: string;
  error?: string;
}

export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, hint, error, required, id, className, ...rest },
  ref,
) {
  const auto = useId();
  const inputId = id ?? auto;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  return (
    <div className={cx('flex flex-col gap-1', className)}>
      <label htmlFor={inputId} className="text-sm font-medium text-text">
        {label}
        {required ? (
          <span className="text-danger" aria-hidden>
            {' *'}
          </span>
        ) : null}
      </label>
      <input
        ref={ref}
        id={inputId}
        required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={[errorId, hintId].filter(Boolean).join(' ') || undefined}
        className={cx(
          'min-h-11 rounded-field border bg-surface px-3 text-base text-text',
          'placeholder:text-text-muted',
          'disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-text-muted',
          error ? 'border-danger' : 'border-border-input',
        )}
        {...rest}
      />
      {error ? (
        <p id={errorId} role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      {hint ? (
        <p id={hintId} className="text-sm text-text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
});

/* ---------------------------------- Money ---------------------------------- */

const MONEY_FMT = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Halalas (integer) -> "1,250.00". Money is never a float (PRD 8.2). */
export function formatMoney(halalas: number): string {
  if (!Number.isSafeInteger(halalas)) {
    throw new TypeError('money must be an integer number of halalas');
  }
  const sign = halalas < 0 ? '-' : '';
  const abs = Math.abs(halalas);
  const riyals = Math.trunc(abs / 100);
  const rest = abs % 100;
  return sign + MONEY_FMT.format(riyals).replace(/\.00$/, '') + '.' + String(rest).padStart(2, '0');
}

export function Money({ halalas, className }: { halalas: number; className?: string }) {
  const amount = formatMoney(halalas);
  return (
    <span
      role="text"
      aria-label={`${amount} ${STRINGS.currencyName}`}
      className={cx('tabular inline-flex items-baseline gap-1', className)}
    >
      {/* dir=ltr isolates the number so a minus sign never flips inside RTL text. */}
      <span dir="ltr">{amount}</span>{' '}
      {/* Fallback mark until the official riyal-symbol SVG is added (open item M1.8). */}
      <span aria-hidden className="text-[0.8em] text-text-muted">
        {STRINGS.currencyShort}
      </span>
    </span>
  );
}

/* ----------------------------------- Chip ---------------------------------- */

export type Tone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'info';

const TONES: Record<Tone, string> = {
  neutral: 'bg-surface-2 text-text',
  primary: 'bg-primary-tint text-primary',
  success: 'bg-surface-2 text-success',
  warning: 'bg-surface-2 text-warning',
  danger: 'bg-surface-2 text-danger',
  info: 'bg-surface-2 text-info',
};

export function Chip({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-flex min-h-7 items-center gap-1 rounded-full px-3 text-sm font-medium',
        TONES[tone],
      )}
    >
      {tone !== 'neutral' ? <span aria-hidden className="size-2 rounded-full bg-current" /> : null}
      {children}
    </span>
  );
}

/* ----------------------------------- Card ---------------------------------- */

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <section className={cx('rounded-card border border-border bg-surface p-4 shadow-1', className)}>
      {children}
    </section>
  );
}

/* --------------------------------- Skeleton -------------------------------- */

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cx('animate-pulse rounded-field bg-surface-2', className)} />;
}

/* -------------------------------- EmptyState ------------------------------- */

export interface EmptyStateProps {
  text: string;
  actionLabel?: string;
  onAction?: () => void;
  illustration?: ReactNode;
}

export function EmptyState({ text, actionLabel, onAction, illustration }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-4 px-4 py-12 text-center">
      {illustration}
      <p className="max-w-80 text-base text-text-muted">{text}</p>
      {actionLabel && onAction ? <Button onClick={onAction}>{actionLabel}</Button> : null}
    </div>
  );
}

/* ---------------------------------- Dialog --------------------------------- */

export interface DialogProps {
  /** The button that opens it. Leave it out when the page opens it with `open`. */
  trigger?: ReactElement;
  /** Opened by the page (for example after a scan); pair with onOpenChange. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  title: string;
  description?: string;
  confirmLabel: string;
  cancelLabel: string;
  tone?: 'primary' | 'danger';
  /** Return false to keep the dialog open (for example when a value is not valid yet). */
  onConfirm: () => void | boolean | Promise<void | boolean>;
  /** Content between the description and the buttons; scrolls when long. */
  children?: ReactNode;
}

export function Dialog({
  trigger,
  open: openProp,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel,
  tone = 'primary',
  onConfirm,
  children,
}: DialogProps) {
  const [openState, setOpenState] = useState(false);
  const open = openProp ?? openState;
  const setOpen = (next: boolean) => {
    if (openProp === undefined) setOpenState(next);
    onOpenChange?.(next);
  };
  const [busy, setBusy] = useState(false);
  async function confirm() {
    setBusy(true);
    try {
      if ((await onConfirm()) === false) return;
      setOpen(false);
    } finally {
      setBusy(false);
    }
  }
  return (
    <RadixDialog.Root open={open} onOpenChange={setOpen}>
      {trigger ? <RadixDialog.Trigger asChild>{trigger}</RadixDialog.Trigger> : null}
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-50 bg-overlay" />
        <RadixDialog.Content
          dir="rtl"
          className={cx(
            'fixed start-1/2 top-1/2 z-50 w-[min(92vw,28rem)] -translate-y-1/2 rtl:translate-x-1/2 ltr:-translate-x-1/2',
            'rounded-card border border-border bg-surface p-6 shadow-2',
          )}
          {...(description ? {} : { 'aria-describedby': undefined })}
        >
          <RadixDialog.Title className="text-xl text-text">{title}</RadixDialog.Title>
          {description ? (
            <RadixDialog.Description className="mt-2 text-base text-text-muted">
              {description}
            </RadixDialog.Description>
          ) : null}
          {children ? <div className="mt-4 max-h-96 overflow-y-auto">{children}</div> : null}
          <div className="mt-6 flex justify-end gap-3">
            <RadixDialog.Close asChild>
              <Button variant="secondary">{cancelLabel}</Button>
            </RadixDialog.Close>
            <Button variant={tone === 'danger' ? 'danger' : 'primary'} loading={busy} onClick={confirm}>
              {confirmLabel}
            </Button>
          </div>
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

export { FileButton } from './file-button';

export { Menu, type MenuItem } from './menu';

export { STRINGS } from './strings';

export { CupIllustration, ReceiptIllustration, ShelfIllustration } from './illustrations';

/* ------------------------------- SelectField ------------------------------- */

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectGroup {
  label: string;
  options: SelectOption[];
}

export interface SelectFieldProps extends Omit<React.SelectHTMLAttributes<HTMLSelectElement>, 'children'> {
  label: string;
  placeholder: string;
  groups: SelectGroup[];
  hint?: string;
  error?: string;
}

/** Native select: full keyboard and screen-reader support on every platform. */
export const SelectField = forwardRef<HTMLSelectElement, SelectFieldProps>(function SelectField(
  { label, placeholder, groups, hint, error, required, id, className, ...rest },
  ref,
) {
  const auto = useId();
  const selectId = id ?? auto;
  const errorId = error ? `${selectId}-error` : undefined;
  const hintId = hint ? `${selectId}-hint` : undefined;
  return (
    <div className={cx('flex flex-col gap-1', className)}>
      <label htmlFor={selectId} className="text-sm font-medium text-text">
        {label}
      </label>
      <select
        ref={ref}
        id={selectId}
        required={required}
        aria-invalid={Boolean(error)}
        aria-describedby={[errorId, hintId].filter(Boolean).join(' ') || undefined}
        className={cx(
          'min-h-11 rounded-field border bg-surface px-3 text-base text-text',
          error ? 'border-danger' : 'border-border-input',
        )}
        {...rest}
      >
        <option value="">{placeholder}</option>
        {groups.map((group) => (
          <optgroup key={group.label} label={group.label}>
            {group.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      {error ? (
        <p id={errorId} role="alert" className="text-sm text-danger">
          {error}
        </p>
      ) : null}
      {hint ? (
        <p id={hintId} className="text-sm text-text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
});
