import { describe, expect, it } from 'vitest';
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

describe('dates and times (PRD 0)', () => {
  it('formats Gregorian with western digits', () => {
    expect(formatDate('2026-11-17')).toBe('17/11/2026');
  });

  it('formats Hijri (Umm al-Qura) for the same day', () => {
    // ICU Umm al-Qura. (The PRD example "26 جمادى الأولى" is off by a month; see decisions.)
    expect(formatHijri('2026-11-17')).toBe('7 جمادى الآخرة 1448 هـ');
  });

  it('uses a 12-hour clock with ص/م in Riyadh time', () => {
    expect(formatTime('2026-11-17T18:14:00Z')).toBe('9:14 م');
    expect(formatTime('08:05')).toBe('8:05 ص');
  });

  it('joins date and time', () => {
    expect(formatDateTime('2026-11-17T18:14:00Z')).toBe('17/11/2026 · 9:14 م');
  });

  it('round-trips datetime-local through a Riyadh ISO value', () => {
    const iso = localToIso('2026-12-01T10:00');
    expect(iso).toBe('2026-12-01T10:00:00+03:00');
    expect(isoToLocal(iso)).toBe('2026-12-01T10:00');
  });
});

describe('money input', () => {
  it('parses riyals text to integer halalas', () => {
    expect(parseRiyals('1,250.5')).toBe(125050);
    expect(parseRiyals('٤٥')).toBe(4500);
    expect(parseRiyals('0.05')).toBe(5);
    expect(parseRiyals('-19.99')).toBe(-1999);
  });

  it('rejects malformed amounts', () => {
    expect(parseRiyals('12.345')).toBeNull();
    expect(parseRiyals('abc')).toBeNull();
    expect(parseRiyals('')).toBeNull();
  });

  it('formats halalas for editing', () => {
    expect(halalasToInput(125050)).toBe('1250.50');
    expect(halalasToInput(-5)).toBe('-0.05');
  });
});
