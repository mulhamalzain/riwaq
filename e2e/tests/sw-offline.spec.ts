import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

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
  // styles and fonts load from the cache and the app renders. Keeping the session across an
  // offline reload is M6.7 (open): today the app falls back to its sign-in screen.
  await expect(page.locator('html')).toHaveAttribute('lang', 'ar');
  await expect(page.getByRole('heading', { level: 1, name: 'تسجيل الدخول' })).toBeVisible();
  expect(await page.evaluate(() => document.fonts.check('16px "IBM Plex Sans Arabic"'))).toBe(true);
  await context.setOffline(false);
});
