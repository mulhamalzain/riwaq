import { expect, test } from '@playwright/test';

// M8.13: until the marketing site (M15), «/» offers clear ways in.
test.use({ serviceWorkers: 'block' });

test('home page links to sign-in and to free start', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  const login = page.getByRole('link', { name: 'تسجيل الدخول' });
  const start = page.getByRole('link', { name: 'ابدأ مجانًا' });
  await expect(login).toHaveAttribute('href', '/login');
  await expect(start).toHaveAttribute('href', '/login');
  await start.click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('heading', { level: 1, name: 'تسجيل الدخول' })).toBeVisible();
});
