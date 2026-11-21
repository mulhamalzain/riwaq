import { describe, expect, it } from 'vitest';
import { brandForWhiteText, contrastRatio } from './contrast';

describe('contrast (WCAG 2.x)', () => {
  it('computes the standard ratios', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBeCloseTo(21, 1);
    expect(contrastRatio('#FFFFFF', '#FFFFFF')).toBeCloseTo(1, 5);
    expect(contrastRatio('#0F5A50', '#FFFFFF')).toBeGreaterThan(4.5); // the product primary
  });

  it('keeps a dark enough brand colour as is', () => {
    expect(brandForWhiteText('#0F5A50')).toEqual({ color: '#0F5A50', corrected: false });
  });

  it('darkens a light brand colour until white text reaches 4.5:1, keeping the hue', () => {
    const out = brandForWhiteText('#F5D90A');
    expect(out.corrected).toBe(true);
    expect(contrastRatio(out.color, '#FFFFFF')).toBeGreaterThanOrEqual(4.5);
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(out.color.slice(i, i + 2), 16));
    expect(r).toBeGreaterThan(b!); // still a yellow-ish tone, not grey
    expect(g).toBeGreaterThan(b!);
  });
});
