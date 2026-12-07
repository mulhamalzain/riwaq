/** M11.11: branch hours are stored as 24h «HH:MM» and shown as 12h with the Arabic marks. */
export const CLOCK_STEPS: string[] = Array.from({ length: 48 }, (_, i) =>
  `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`,
);

export function formatClock(hhmm: string, marks: { am: string; pm: string }): string {
  const [h = 0, m = 0] = hhmm.split(':').map(Number);
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, '0')} ${h < 12 ? marks.am : marks.pm}`;
}
