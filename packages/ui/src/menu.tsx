import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';

export interface MenuItem {
  label: string;
  onSelect: () => void;
  icon?: ReactNode;
  disabled?: boolean;
  current?: boolean;
}

/**
 * A small menu of named actions behind one button («⋯», the shop switcher). Every action shows its
 * text; arrows, Home, End and Esc work; closing returns focus to the button.
 */
export function Menu({ label, trigger, items, className, align = 'end' }: {
  label: string;
  /** Content of the button. `label` names it for screen readers and as a tooltip. */
  trigger: ReactNode;
  items: MenuItem[];
  className?: string;
  align?: 'start' | 'end';
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    root.current?.querySelector<HTMLElement>('[role=menuitem]:not(:disabled)')?.focus();
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);

  function close() {
    setOpen(false);
    button.current?.focus();
  }

  function onKeyDown(e: KeyboardEvent) {
    if (!open) return;
    const all = [...(root.current?.querySelectorAll<HTMLElement>('[role=menuitem]:not(:disabled)') ?? [])];
    const at = all.indexOf(document.activeElement as HTMLElement);
    const go = (i: number) => {
      e.preventDefault();
      all[(i + all.length) % all.length]?.focus();
    };
    if (e.key === 'Escape') {
      e.stopPropagation();
      close();
    } else if (e.key === 'ArrowDown') go(at + 1);
    else if (e.key === 'ArrowUp') go(at - 1);
    else if (e.key === 'Home') go(0);
    else if (e.key === 'End') go(all.length - 1);
    else if (e.key === 'Tab') setOpen(false);
  }

  return (
    <div ref={root} className="relative" onKeyDown={onKeyDown}>
      <button ref={button} type="button" aria-label={label} title={label} aria-haspopup="menu" aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={() => setOpen((o) => !o)}
        className={className ?? 'inline-flex size-11 items-center justify-center rounded-button text-text hover:bg-surface-2'}>
        {trigger}
      </button>
      {open ? (
        <div id={id} role="menu" aria-label={label}
          className={`absolute top-full z-50 mt-1 flex max-h-[70dvh] w-max min-w-48 max-w-[min(80vw,20rem)] flex-col overflow-y-auto rounded-card border border-border bg-surface p-1 shadow-2 ${align === 'end' ? 'end-0' : 'start-0'}`}>
          {items.map((item) => (
            <button key={item.label} type="button" role="menuitem" disabled={item.disabled} aria-current={item.current || undefined}
              onClick={() => {
                close();
                item.onSelect();
              }}
              className="flex min-h-11 items-center gap-3 rounded-button px-3 py-2 text-start text-base text-text hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50 aria-[current=true]:bg-primary-tint aria-[current=true]:text-primary">
              {item.icon}
              <span className="wrap-break-word">{item.label}</span>
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
