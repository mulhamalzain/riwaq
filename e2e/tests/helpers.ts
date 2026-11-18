import type { Page } from '@playwright/test';

/** Pages covered by the Arabic, accessibility and console checks. Grows with each milestone. */
export const PAGES = ['/', '/login', '/_design'] as const;

/** Same allowlist as scripts/audit_arabic.py (PRD 0). */
export const ALLOWED_LATIN = [
  'Apple Wallet', 'Google Wallet', 'Apple Pay', '05xxxxxxxx', 'SKU', 'QR', 'PDF', 'Excel', 'CSV', 'PIN',
];

export function latinWords(text: string): string[] {
  let cleaned = text;
  for (const allowed of ALLOWED_LATIN) cleaned = cleaned.split(allowed).join(' ');
  return cleaned.match(/[A-Za-z]{2,}/g) ?? [];
}

/** Visible text plus every text a user can see or hear through attributes. */
export async function visibleStrings(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const out: string[] = [document.title];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const parent = node.parentElement;
      if (!parent || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(parent.tagName)) continue;
      const style = getComputedStyle(parent);
      if (style.display === 'none' || style.visibility === 'hidden') continue;
      const text = node.textContent?.trim();
      if (text) out.push(text);
    }
    for (const el of document.querySelectorAll('[aria-label],[placeholder],[alt],[title]')) {
      for (const attr of ['aria-label', 'placeholder', 'alt', 'title']) {
        const value = el.getAttribute(attr);
        if (value) out.push(value);
      }
    }
    return out;
  });
}

/** Wait until fonts and lazy routes have settled so checks see the final page. */
export async function settle(page: Page): Promise<void> {
  await page.waitForLoadState('networkidle');
  // Routes are lazy-loaded; network idle can fire before React renders the page.
  // Every page has exactly one h1, so wait for it before checking or capturing.
  await page.locator('h1').first().waitFor({ state: 'visible' });
  await page.evaluate(() => document.fonts.ready);
}
