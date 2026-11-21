import { expect, test, type Locator } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M8.7-fix: the assistant's suggestion buttons meet WCAG AA (4.5:1) in light and dark.
test.use({ serviceWorkers: 'block' });

async function ratio(el: Locator): Promise<number> {
  return el.evaluate((node) => {
    const lum = (rgb: string) => {
      const [r, g, b] = (rgb.match(/\d+(\.\d+)?/g) ?? []).slice(0, 3).map(Number).map((v) => {
        const c = v / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
    };
    const s = getComputedStyle(node);
    const [a, b] = [lum(s.color), lum(s.backgroundColor)].sort((x, y) => y - x);
    return (a! + 0.05) / (b! + 0.05);
  });
}

for (const scheme of ['light', 'dark'] as const) {
  test(`suggestion buttons meet AA contrast in ${scheme} mode @api`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: scheme });
    await signupOwner(page, 'مقهى التباين', 'cafe');
    await page.getByRole('button', { name: 'اسأل رِواق' }).click();
    const list = page.getByRole('dialog', { name: 'مساعد رِواق' }).getByRole('listitem').getByRole('button');
    await expect(list.first()).toBeVisible();
    for (const button of await list.all()) {
      // Wait out the 120ms colour transition before reading the colours.
      await expect.poll(() => ratio(button)).toBeGreaterThanOrEqual(4.5);
    }
  });
}
