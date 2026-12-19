import { expect, test } from '@playwright/test';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

test('M15.4-M15.6 free tools, help center, live status, and SEO prerender @api', async ({ page, request }) => {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));

  await page.goto('/tools');
  await expect(page.getByRole('heading', { level: 1, name: /أدوات مجانية/ })).toBeVisible();
  await expectNothingClipped(page, '/tools');
  await page.getByLabel('المبلغ').fill('100');
  await expect(page.getByText('115.00')).toBeVisible();
  await page.getByRole('tab', { name: /فاتورة بسيطة/ }).click();
  await expect(page.getByText(/غير ضريبية/)).toBeVisible();

  await page.goto('/help');
  await expect(page.getByRole('heading', { level: 1, name: 'مركز المساعدة' })).toBeVisible();
  await expectNothingClipped(page, '/help');
  await page.getByRole('searchbox').fill('الفوترة');
  await expect(page.getByRole('heading', { level: 2, name: /الفوترة الإلكترونية/ })).toBeVisible();

  await page.goto('/status');
  await expect(page.getByRole('heading', { level: 1, name: 'حالة المنصة' })).toBeVisible();
  await expect(page.getByText('قاعدة البيانات')).toBeVisible();
  await expect(page.getByText(/يعمل بشكل طبيعي/).first()).toBeVisible();
  await expectNothingClipped(page, '/status');

  // Verify SEO & prerendered HTML served by production Nginx (port 8080)
  const robots = await request.get('http://127.0.0.1:8080/robots.txt');
  expect(robots.status()).toBe(200);
  expect(await robots.text()).toContain('Sitemap:');

  const sitemap = await request.get('http://127.0.0.1:8080/sitemap.xml');
  expect(sitemap.status()).toBe(200);
  expect(await sitemap.text()).toContain('/for/restaurant');

  const pricingHtml = await request.get('http://127.0.0.1:8080/pricing');
  expect(pricingHtml.status()).toBe(200);
  const rawHtml = await pricingHtml.text();
  expect(rawHtml).toContain('application/ld+json');
  expect(rawHtml).toContain('الأسعار والباقات');

  expect(errors).toEqual([]);
});
