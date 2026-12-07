import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.10 (PRD 13.5): bulk price change for chosen products, Excel export, and import with a
// preview and an Arabic error per bad row before anything changes.
test.use({ serviceWorkers: 'block' });

test('bulk edit, export and import with preview @api', async ({ page }) => {
  test.slow(); // sign-up, bulk edit, download, two uploads
  await signupOwner(page, 'بقالة الأدوات', 'grocery');
  await openNav(page, 'المخزون');
  await page.getByRole('link', { name: 'تعديل جماعي واستيراد' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'تعديل جماعي واستيراد' })).toBeVisible();

  await page.getByRole('checkbox', { name: 'حليب لتر', exact: true }).check();
  await page.getByRole('checkbox', { name: 'تونة', exact: true }).check();
  await page.getByLabel('تغيير السعر بنسبة ٪').fill('10');
  await page.getByRole('button', { name: 'تطبيق على المحدد' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'عُدّل منتجان.' })).toBeVisible();
  await expectNothingClipped(page, 'التعديل الجماعي');

  await page.getByRole('tab', { name: 'استيراد وتصدير' }).click();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'تنزيل المنتجات (Excel)' }).click();
  expect((await download).suggestedFilename()).toMatch(/\.xlsx$/);

  const csv = '﻿الاسم,السعر,الفئة,الضريبة ٪,الباركود,يُباع بالوزن\nعسل سدر,120,,15,,لا\n,5,,15,,لا\n';
  await page.getByLabel('ملف المنتجات (Excel أو CSV)').setInputFiles({ name: 'منتجات.csv', mimeType: 'text/csv', buffer: Buffer.from(csv, 'utf-8') });
  await page.getByRole('button', { name: 'معاينة' }).click();
  await expect(page.getByText('منتجات جديدة: 1')).toBeVisible();
  await expect(page.getByText('السطر 3: اكتب اسم المنتج.')).toBeVisible();
  await expectNothingClipped(page, 'معاينة الاستيراد');
  await page.getByRole('button', { name: 'استيراد' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'تم الاستيراد: أُضيف 1 وحُدّث 0.' })).toBeVisible();

  await openNav(page, 'المخزون');
  await expect(page.getByRole('heading', { name: 'عسل سدر', exact: true })).toBeVisible();
});
