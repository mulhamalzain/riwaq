/**
 * Display formatting (PRD 0): western digits, Riyadh time, 12-hour clock with ص/م,
 * Gregorian first and Hijri (Umm al-Qura) for detailed views.
 */
const TZ = 'Asia/Riyadh';

const gregorianDate = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', {
  timeZone: TZ, day: '2-digit', month: '2-digit', year: 'numeric',
});
const hijriDate = new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura-nu-latn', {
  timeZone: TZ, day: 'numeric', month: 'long', year: 'numeric',
});
const clock = new Intl.DateTimeFormat('ar-SA-u-nu-latn', {
  timeZone: TZ, hour: 'numeric', minute: '2-digit', hour12: true,
});

/** Strip RTL marks Intl inserts so values compare and copy cleanly. */
function clean(s: string): string {
  return s.replace(/[‎‏؜]/g, '');
}

export function formatDate(iso: string): string {
  // Plain dates (YYYY-MM-DD) are calendar days, not instants: format at noon to avoid
  // shifting a day across time zones.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+03:00`) : new Date(iso);
  return clean(gregorianDate.format(d));
}

export function formatHijri(iso: string): string {
  const d = /^\d{4}-\d{2}-\d{2}$/.test(iso) ? new Date(`${iso}T12:00:00+03:00`) : new Date(iso);
  return clean(hijriDate.format(d));
}

export function formatTime(value: string): string {
  // "HH:MM" (time field) or a full ISO instant.
  const d = /^\d{2}:\d{2}/.test(value) ? new Date(`2000-01-01T${value.slice(0, 5)}:00+03:00`) : new Date(value);
  return clean(clock.format(d));
}

export function formatDateTime(iso: string): string {
  return `${formatDate(iso)} · ${formatTime(iso)}`;
}

/** Riyals text (as typed) -> integer halalas, or null when not a valid amount. */
export function parseRiyals(text: string): number | null {
  const normalized = text.replace(/[٠-٩]/g, (d) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(d))).replace(/,/g, '').trim();
  if (!/^-?\d+(\.\d{1,2})?$/.test(normalized)) return null;
  const [whole, frac = ''] = normalized.replace('-', '').split('.');
  const halalas = Number(whole) * 100 + Number(frac.padEnd(2, '0'));
  return normalized.startsWith('-') ? -halalas : halalas;
}

export function halalasToInput(halalas: number): string {
  const sign = halalas < 0 ? '-' : '';
  const abs = Math.abs(halalas);
  return `${sign}${Math.trunc(abs / 100)}.${String(abs % 100).padStart(2, '0')}`;
}

/** <input type="datetime-local"> value <-> ISO with Riyadh offset (stored unambiguous). */
export function localToIso(local: string): string {
  return local ? `${local.length === 16 ? `${local}:00` : local}+03:00` : '';
}

export function isoToLocal(iso: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  const riyadh = new Date(d.getTime() + 3 * 3600_000);
  return riyadh.toISOString().slice(0, 16);
}
