import { describe, expect, it } from 'vitest';
import { CLOCK_STEPS, formatClock } from './clock';
import ar from '../i18n/ar.json';

const MARKS = { am: ar.branches.am, pm: ar.branches.pm };

describe('branch hours (M11.11)', () => {
  it('shows 24h times as 12h with ص or م', () => {
    expect(formatClock('08:00', MARKS)).toBe('8:00 ص');
    expect(formatClock('00:30', MARKS)).toBe('12:30 ص');
    expect(formatClock('12:00', MARKS)).toBe('12:00 م');
    expect(formatClock('23:30', MARKS)).toBe('11:30 م');
  });

  it('offers every half hour of the day', () => {
    expect(CLOCK_STEPS).toHaveLength(48);
    expect(CLOCK_STEPS[0]).toBe('00:00');
    expect(CLOCK_STEPS[47]).toBe('23:30');
  });
});
