import { expect, test } from '@playwright/test';
import { settle } from './helpers';

// PRD 6.6 / 18.1: visual regression of the component gallery (diff <= 0.1%).
// Which devices run these is decided by tags in playwright.config.ts, not by skip().
for (const scheme of ['light', 'dark'] as const) {
  test(`gallery ${scheme} @visual`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme, reducedMotion: 'reduce' });
    await page.goto('/_design');
    await settle(page);
    await expect(page).toHaveScreenshot(`design-${scheme}.png`, { fullPage: true });
  });
}

test('text zoom 130% keeps the gallery free of horizontal overflow @zoom', async ({ page }) => {
  await page.goto('/_design');
  await settle(page);
  await page.addStyleTag({ content: 'html { font-size: 130% !important; }' });
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});
