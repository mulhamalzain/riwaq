import { expect, test } from '@playwright/test';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

test('M15 marketing pages, pricing calculator, legal pages, and contact form @api', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));

  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'كل محلك… في شاشة واحدة' })).toBeVisible();
  await expectNothingClipped(page, '/');

  await page.goto('/for/restaurant');
  await expect(page.getByRole('heading', { level: 1, name: /مطعم/ })).toBeVisible();
  await expect(page.getByRole('link', { name: 'ابدأ بهذا النشاط' })).toHaveAttribute('href', '/login');
  await expectNothingClipped(page, '/for/restaurant');

  await page.goto('/pricing');
  await expect(page.getByRole('heading', { level: 1, name: /الأسعار والباقات/ })).toBeVisible();
  await page.getByRole('button', { name: /سنوي/ }).click();
  await page.getByRole('button', { name: 'زيادة فرع' }).click();
  await expectNothingClipped(page, '/pricing');

  await page.goto('/privacy');
  await expect(page.getByRole('heading', { level: 1, name: /سياسة الخصوصية/ })).toBeVisible();
  await expectNothingClipped(page, '/privacy');

  await page.goto('/terms');
  await expect(page.getByRole('heading', { level: 1, name: /الشروط والأحكام/ })).toBeVisible();
  await expectNothingClipped(page, '/terms');

  await page.goto('/contact');
  await expect(page.getByRole('heading', { level: 1, name: 'تواصل معنا' })).toBeVisible();
  await expectNothingClipped(page, '/contact');
  await page.getByLabel('الاسم').fill('ملهم الزين');
  await page.getByLabel('رقم الجوال').fill('0501234567');
  await page.getByLabel('اسم النشاط').fill('مقهى رِواق التجريبي');
  await page.getByRole('button', { name: 'أرسل' }).click();
  await expect(page.getByRole('heading', { name: 'تم استلام طلبك' })).toBeVisible();

  expect(errors).toEqual([]);
});
