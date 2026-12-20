import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

test('M17 devices management, Arabic raster test-print, drawer kick & scale read @api', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource|403/.test(m.text())) errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));

  await signupOwner(page, 'مقهى الأجهزة', 'cafe');

  await page.goto('/settings/devices');
  await expect(page.getByRole('heading', { level: 1, name: 'الطابعات والأجهزة' })).toBeVisible();
  await expectNothingClipped(page, '/settings/devices');

  // Add receipt printer and test Arabic raster print + drawer kick
  await page.getByLabel('اسم الجهاز').fill('طابعة الكاشير 80');
  await page.getByLabel('نوع الجهاز').selectOption('receipt_printer');
  await page.getByRole('button', { name: 'إضافة جهاز' }).click();
  await expect(page.getByText('طابعة الكاشير 80')).toBeVisible();

  await page.getByRole('button', { name: 'طباعة تجريبية' }).click();
  await expect(page.getByText('تم إرسال الطباعة النقطية العربية بنجاح.')).toBeVisible();
  await expect(page.getByAltText('معاينة الإيصال النقطي العربي')).toBeVisible();

  await page.getByRole('button', { name: 'اختبار فتح الدرج' }).click();
  await expect(page.getByText('تم إرسال أمر فتح الدرج.')).toBeVisible();

  // Add scale and test reading
  await page.getByLabel('اسم الجهاز').fill('ميزان الفواكه');
  await page.getByLabel('نوع الجهاز').selectOption('scale');
  await page.getByRole('button', { name: 'إضافة جهاز' }).click();
  await expect(page.getByText('ميزان الفواكه')).toBeVisible();

  await page.getByRole('button', { name: 'اختبار قراءة الميزان' }).click();
  await expect(page.getByText('قراءة الميزان: 1.250 كغ')).toBeVisible();

  expect(errors).toEqual([]);
});
