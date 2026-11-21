import tokens from '../../../../packages/brand/tokens.json';

/** Text on a tenant brand colour is the identity's on-primary (white); fallback is the text token. */
const ON_BRAND = tokens.light['on-primary'];
const DARKEST = tokens.light.text;

/** WCAG 2.x contrast helpers for tenant colours (identity rule: tenant brand colour is
 * auto-corrected for contrast). Colours are "#RRGGBB". */

function channels(hex: string): [number, number, number] {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as [number, number, number];
}

function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

const hex2 = (v: number) => Math.round(v).toString(16).padStart(2, '0').toUpperCase();

/** The brand colour used behind white text: the chosen one if it reaches 4.5:1, otherwise the
 * same hue darkened step by step until it does. */
export function brandForWhiteText(color: string, min = 4.5): { color: string; corrected: boolean } {
  const base = color.toUpperCase();
  if (contrastRatio(base, ON_BRAND) >= min) return { color: base, corrected: false };
  const [r, g, b] = channels(base);
  for (let f = 0.95; f > 0; f -= 0.05) {
    const next = `#${hex2(r * f)}${hex2(g * f)}${hex2(b * f)}`;
    if (contrastRatio(next, ON_BRAND) >= min) return { color: next, corrected: true };
  }
  return { color: DARKEST, corrected: true };
}
