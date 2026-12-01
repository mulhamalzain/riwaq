import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { DateInput } from './DateInput';

function Harness({ kind, start = '', log }: { kind: 'date' | 'time' | 'datetime'; start?: string; log: (string | null)[] }) {
  const [value, setValue] = useState<string>(start);
  return <DateInput label="الموعد" kind={kind} value={value} onChange={(v) => { log.push(v); setValue(v ?? ''); }} />;
}
const set = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe('DateInput', () => {
  it('gives a date only when all parts are there, whatever the order', () => {
    const log: (string | null)[] = [];
    render(<Harness kind="date" log={log} />);
    set('السنة', '2026');
    set('اليوم', '09');
    expect(log.at(-1) ?? null).toBeNull();
    set('الشهر', '12');
    expect(log.at(-1)).toBe('2026-12-09');
    expect(screen.getByLabelText('السنة')).toHaveValue('2026');
  });

  it('refuses a day the month does not have', () => {
    const log: (string | null)[] = [];
    render(<Harness kind="date" start="2026-01-31" log={log} />);
    set('الشهر', '02');
    expect(log.at(-1)).toBe('2026-02-28');
    expect(screen.getByLabelText('اليوم')).toHaveValue('28');
  });

  it('reads Arabic digits in the year', () => {
    const log: (string | null)[] = [];
    render(<Harness kind="date" start="2026-01-05" log={log} />);
    set('السنة', '٢٠٢٧');
    expect(log.at(-1)).toBe('2027-01-05');
  });

  it('uses 12 hours with ص and م', () => {
    const log: (string | null)[] = [];
    render(<Harness kind="datetime" start="2026-12-01T13:05" log={log} />);
    expect(screen.getByLabelText('الساعة')).toHaveValue('1');
    expect(screen.getByLabelText('ص أو م')).toHaveValue('pm');
    set('ص أو م', 'am');
    expect(log.at(-1)).toBe('2026-12-01T01:05');
    set('الساعة', '12');
    expect(log.at(-1)).toBe('2026-12-01T00:05');
  });

  it('a time alone, and clearing a part clears the value', () => {
    const log: (string | null)[] = [];
    render(<Harness kind="time" log={log} />);
    set('الساعة', '9');
    set('الدقيقة', '30');
    expect(log.at(-1)).toBe('09:30');
    set('الساعة', '');
    expect(log.at(-1)).toBeNull();
    expect(screen.getByLabelText('الدقيقة')).toHaveValue('30');
  });
});
