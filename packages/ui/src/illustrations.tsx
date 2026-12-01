/** Line illustrations for empty states (PRD 6.4): one stroke drawing, teal + gold, no people. */

const STROKE = { fill: 'none', strokeWidth: 1.75, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;

export function CupIllustration({ size = 96 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 96 96" aria-hidden="true" focusable="false">
      <path d="M22 40h44v18a20 20 0 0 1-20 20h-4a20 20 0 0 1-20-20z" stroke="var(--primary)" {...STROKE} />
      <path d="M66 46h6a8 8 0 0 1 0 16h-7" stroke="var(--primary)" {...STROKE} />
      <path d="M16 84h60" stroke="var(--primary)" {...STROKE} />
      <path d="M36 18c-3 4 3 8 0 12M46 14c-3 5 3 10 0 16M56 18c-3 4 3 8 0 12" stroke="var(--accent)" {...STROKE} />
    </svg>
  );
}

export function ShelfIllustration({ size = 96 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 96 96" aria-hidden="true" focusable="false">
      <path d="M16 18v66M80 18v66M16 44h64M16 74h64" stroke="var(--primary)" {...STROKE} />
      <path d="M26 44V28h14v16M58 44V32a6 6 0 0 1 12 0v12" stroke="var(--primary)" {...STROKE} />
      <path d="M42 74V58h20v16M42 64h20" stroke="var(--accent)" {...STROKE} />
    </svg>
  );
}

export function ReceiptIllustration({ size = 96 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 96 96" aria-hidden="true" focusable="false">
      <path d="M26 12h44v72l-7-5-7 5-7-5-7 5-7-5-9 5z" stroke="var(--primary)" {...STROKE} />
      <path d="M36 30h24M36 40h24M36 50h14" stroke="var(--primary)" {...STROKE} />
      <path d="M36 64h24" stroke="var(--accent)" {...STROKE} />
    </svg>
  );
}
