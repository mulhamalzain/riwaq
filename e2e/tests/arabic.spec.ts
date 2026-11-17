import { expect, test } from '@playwright/test';
import { PAGES, latinWords, settle, visibleStrings } from './helpers';

// PRD 0 / 18.2 #21: every page is Arabic RTL with zero disallowed Latin text,
// and no console errors.
for (const path of PAGES) {
  test(`Arabic only, RTL, no console errors: ${path}`, async ({ page }) => {
    const errors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(msg.text());
    });
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto(path);
    await settle(page);

    await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
    await expect(page.locator('html')).toHaveAttribute('dir', 'rtl');

    const offenders = (await visibleStrings(page))
      .map((text) => ({ text, words: latinWords(text) }))
      .filter((s) => s.words.length > 0);
    expect(offenders, 'visible Latin text').toEqual([]);
    expect(errors, 'console errors').toEqual([]);
  });
}
