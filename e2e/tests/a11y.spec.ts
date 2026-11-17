import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { PAGES, settle } from './helpers';

// PRD 17 / 18.1: zero critical or serious axe violations, in light and dark mode.
for (const scheme of ['light', 'dark'] as const) {
  for (const path of PAGES) {
    test(`axe (${scheme}): ${path}`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      await page.goto(path);
      await settle(page);
      const results = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
        .analyze();
      const blocking = results.violations
        .filter((v) => v.impact === 'critical' || v.impact === 'serious')
        .map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.map((n) => n.target.join(' ')).slice(0, 5) }));
      expect(blocking).toEqual([]);
    });
  }
}

test('keyboard: every control on /_design is reachable with Tab and shows a focus ring @keyboard', async ({ page }) => {
  await page.goto('/_design');
  await settle(page);
  // Disabled controls are correctly skipped by Tab, so they are not expected.
  const controls = await page.locator('button:visible:not([disabled]), input:visible:not([disabled])').count();
  const seen = new Set<string>();
  for (let i = 0; i < controls + 2; i++) {
    await page.keyboard.press('Tab');
    const info2 = await page.evaluate((n) => {
      const el = document.activeElement as HTMLElement | null;
      if (!el || el === document.body) return null;
      // Tag each element once so identical-looking buttons are still counted separately.
      el.dataset.kbId ??= String(n);
      const outline = getComputedStyle(el).outlineStyle;
      return { key: `${el.dataset.kbId}:${el.outerHTML.slice(0, 60)}`, outline };
    }, i);
    if (info2) {
      expect(info2.outline, `focus ring on ${info2.key}`).not.toBe('none');
      seen.add(info2.key);
    }
  }
  expect(seen.size).toBeGreaterThanOrEqual(controls);
});
