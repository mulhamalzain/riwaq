import { useId, useRef } from 'react';

/** File picker with our own Arabic button: the browser's control shows English text. The hidden
 * input keeps keyboard focus, and the ring shows on the button. */
export function FileButton({ label, accept, disabled, onFile }: { label: string; accept: string; disabled?: boolean; onFile: (file: File) => void }) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  return (
    <div>
      <input ref={input} id={id} type="file" accept={accept} disabled={disabled} className="peer sr-only"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) onFile(file);
          if (input.current) input.current.value = ''; // choosing the same file again works
        }} />
      <label htmlFor={id}
        className="inline-flex min-h-11 cursor-pointer items-center rounded-button border border-border-input bg-surface px-4 py-1 font-medium text-text hover:bg-surface-2 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--focus)] peer-disabled:cursor-not-allowed peer-disabled:opacity-50">
        {label}
      </label>
    </div>
  );
}
