import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// UX-1.13 (owner's identity decision, 2026-12-01): behind a dialog, dark mode uses the dark token
// surface-2, never a light grey. Light mode keeps its dark veil.
test.use({ serviceWorkers: 'block' });

test('the veil behind every dialog is dark in both modes @api', async ({ page }) => {
  test.slow(); // sign-up + cashier + designer
  await signupOwner(page, 'مطعم الخلفية', 'restaurant');

  // Colours as the browser paints them: the veil's own colour, and the token it must come from.
  const veil = () => page.evaluate(() => {
    const overlay = [...document.querySelectorAll<HTMLElement>('body > div')].find((el) => {
      const s = getComputedStyle(el);
      return s.position === 'fixed' && s.inset === '0px' && el.getAttribute('role') !== 'dialog';
    });
    if (!overlay) return null;
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 1;
    const ctx = canvas.getContext('2d')!;
    const px = (color: string) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      return [...ctx.getImageData(0, 0, 1, 1).data];
    };
    const root = getComputedStyle(document.documentElement);
    return { veil: px(getComputedStyle(overlay).backgroundColor), surface2: px(root.getPropertyValue('--surface-2').trim()), text: px(root.getPropertyValue('--text').trim()) };
  });
  const near = (a: number[], b: number[]) => [0, 1, 2].every((i) => Math.abs(a[i]! - b[i]!) <= 3);

  async function check() {
    await expect(page.getByRole('dialog')).toBeVisible();
    await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' });
    await expect.poll(async () => { const v = await veil(); return v !== null && near(v.veil, v.surface2); }).toBe(true);
    expect((await veil())!.veil[3]).toBeGreaterThan(150); // covers the page behind it
    await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' });
    await expect.poll(async () => { const v = await veil(); return v !== null && near(v.veil, v.text); }).toBe(true);
    // On a phone the bottom bar is fixed too: nothing may stay lit above the veil.
    const size = page.viewportSize()!;
    await page.setViewportSize({ width: 390, height: 844 });
    const layers = await page.evaluate(() => {
      const z = (el: Element) => Number(getComputedStyle(el).zIndex) || 0;
      const fixed = [...document.querySelectorAll('body *')].filter((el) => getComputedStyle(el).position === 'fixed');
      const dialog = document.querySelector('[role=dialog]')!;
      const overlay = fixed.find((el) => el.parentElement === document.body && el !== dialog && getComputedStyle(el).inset === '0px')!;
      return { veil: z(overlay), page: Math.max(0, ...fixed.filter((el) => el !== overlay && !dialog.contains(el)).map(z)), dialog: z(dialog) };
    });
    expect(layers.veil).toBeGreaterThan(layers.page);
    expect(layers.dialog).toBeGreaterThanOrEqual(layers.veil);
    await page.setViewportSize(size);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
  }

  // Deleting a product, closing the drawer, resetting to the template: one shared dialog, all uses.
  await page.goto('/app/products');
  await page.getByRole('link', { name: 'كباب لحم', exact: true }).click();
  // Exact: the list page also has «حذف كل المنتجات النموذجية» (M9.8a); on a slow phone a partial
  // match could tap it before the product page opens.
  await page.getByRole('button', { name: 'حذف', exact: true }).click();
  await check();
  await page.goto('/pos');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('link', { name: 'إغلاق الصندوق' }).click();
  await page.getByRole('button', { name: 'إغلاق الصندوق' }).click();
  await check();
  await page.goto('/designer?tab=advanced');
  await page.getByRole('button', { name: 'الرجوع إلى القالب الأصلي' }).click();
  await check();
});
