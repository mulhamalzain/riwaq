import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M8.13: the service worker registers on the production build and serves the app shell
// with no network (PRD 13.14). Runs on `vite preview` and, with E2E_BASE_URL=http://localhost:8080,
// on the Docker (nginx) build.
test.use({ serviceWorkers: 'allow' });

test('service worker registers and the app opens after a reload with no internet @api', async ({ page, context }) => {
  test.slow(); // sign-up + service worker install (precache) + two reloads
  await signupOwner(page, 'مقهى بلا شبكة', 'cafe');
  const scope = await page.evaluate(async () => (await navigator.serviceWorker.ready).scope);
  expect(new URL(scope).pathname).toBe('/');

  await page.reload(); // the next load is controlled by the worker
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.state ?? 'none')).toBe('activated');

  await context.setOffline(true);
  await page.reload();
  // Without the worker the browser would show its own error page. With it, the app's code,
  // styles and fonts load from the cache, and the owner is still inside their shop (M6.7).
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.getByRole('heading', { level: 1, name: 'أهلًا بك في مقهى بلا شبكة' })).toBeVisible();
  expect(await page.evaluate(() => document.fonts.check('16px "IBM Plex Sans Arabic"'))).toBe(true);
  await context.setOffline(false);
});

// M6.7: a reload with no internet keeps the shop open and selling; back online, the session
// renews by itself and the sale arrives once.
test('reload with no internet: still signed in, sells, then syncs @api', async ({ page, context }) => {
  test.slow(); // sign-up + service worker install + offline reload
  await signupOwner(page, 'مقهى الانقطاع', 'cafe');
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await page.reload();
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller?.state ?? 'none')).toBe('activated');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();

  await context.setOffline(true);
  await page.reload();
  const status = page.getByRole('status', { name: 'حالة الاتصال' });
  await expect(status).toContainText('بدون إنترنت');
  await expect(page.getByRole('button', { name: 'محلاتك: مقهى الانقطاع' })).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'القائمة الرئيسية' }).getByRole('link', { name: 'المنتجات' }).first()).toBeAttached();
  await page.getByRole('button', { name: /^ماء/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await expect(status).toContainText('عملية واحدة بانتظار الإرسال');

  await context.setOffline(false);
  await expect(status).toContainText('متصل', { timeout: 20_000 });
  await expect(status).not.toContainText('بانتظار الإرسال');
  await page.goto('/app/invoices');
  await expect(page.getByText('2.00').first()).toBeVisible();
});
