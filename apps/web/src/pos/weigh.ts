/**
 * M9.5a: selling by the kilo and with a barcode reader (PRD 13.2, 15).
 * Weights are kept as grams (the server's qty_milli); prices of weighed goods are per kilo.
 */

/** A reader types a whole code within milliseconds and ends with Enter; people type slowly. */
export class ScanDetector {
  private buffer = '';
  private last = 0;

  constructor(private readonly maxGapMs = 50, private readonly minLength = 4) {}

  /** Feed every key; returns the scanned code when a fast burst ends with Enter. */
  feed(key: string, at: number): string | null {
    const gap = at - this.last;
    this.last = at;
    if (key === 'Enter') {
      const code = this.buffer;
      this.buffer = '';
      return code.length >= this.minLength && gap <= this.maxGapMs ? code : null;
    }
    if (key.length !== 1) return null;
    this.buffer = gap <= this.maxGapMs ? this.buffer + key : key;
    return null;
  }
}

const ARABIC_DIGITS = /[٠-٩]/g;

/** «1.25» or «١٫٢٥» kilos -> 1250 grams; null when empty, zero, over 1000 kg or finer than a gram. */
export function parseKilos(text: string): number | null {
  const plain = text.trim().replace(ARABIC_DIGITS, (d) => String(d.charCodeAt(0) - 0x660)).replace(/[٫,]/, '.');
  if (!/^\d+(\.\d{1,3})?$/.test(plain)) return null;
  const [whole = '0', frac = ''] = plain.split('.');
  const grams = Number(whole) * 1000 + Number(frac.padEnd(3, '0'));
  return grams > 0 && grams <= 1_000_000 ? grams : null;
}

/** 1250 -> «1.250». */
export function formatKilos(grams: number): string {
  return (grams / 1000).toFixed(3);
}
