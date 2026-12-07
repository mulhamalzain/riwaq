import { expect, test } from '@playwright/test';
import { openNav, showAllLinks, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.1 (PRD 13.5 «المخزون»): the owner sees what is in stock, receives goods, corrects the count
// with a reason, and sets when a product counts as running low. Service shops have no stock screen.
test.use({ serviceWorkers: 'block' });

test('stock screen: receive, adjust with a reason, own low level @api', async ({ page }) => {
  test.slow(); // sign-up and four saves
  await signupOwner(page, 'بقالة المخزون', 'grocery');
  await openNav(page, 'المخزون');
  await expect(page.getByRole('heading', { level: 1, name: 'المخزون' })).toBeVisible();
  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await expect(milk).toContainText('الكمية: 0');

  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  let dialog = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await dialog.getByLabel('الكمية', { exact: true }).fill('12');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('status').filter({ hasText: 'حُدّث مخزون حليب لتر.' })).toBeVisible();
  await expect(milk).toContainText('الكمية: 12');

  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  dialog = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await dialog.getByLabel('نوع الحركة').selectOption({ label: 'نقص يدوي' });
  await dialog.getByLabel('الكمية', { exact: true }).fill('2');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog.getByText('اكتب سبب التعديل.')).toBeVisible();
  await dialog.getByLabel('السبب').fill('عبوتان تالفتان');
  await dialog.getByLabel('تنبيه عند وصول الكمية إلى').fill('15');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(milk).toContainText('الكمية: 10');
  await expect(milk).toContainText('قارب على النفاد');
  await expectNothingClipped(page, 'المخزون');
});

test('a barber has no stock screen @api', async ({ page }) => {
  // Measured 2026-12-07: 6.8-13.6 s alone, but sign-up on WebKit under two workers ran out of
  // the default 30 s twice (once in sign-up, once waiting for the menu). Same budget as the others.
  test.slow();
  await signupOwner(page, 'حلاق بلا مخزون', 'barber');
  await showAllLinks(page);
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await expect(nav.getByRole('link', { name: 'الخدمات', exact: true })).toBeVisible();
  await expect(nav.getByRole('link', { name: 'المخزون', exact: true })).toHaveCount(0);
});

test('waste: recorded with its reason and valued at the cost @api', async ({ page }) => {
  test.slow(); // sign-up and three saves
  await signupOwner(page, 'بقالة الهدر', 'grocery');
  await openNav(page, 'المخزون');
  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  let dialog = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await dialog.getByLabel('الكمية', { exact: true }).fill('10');
  await dialog.getByLabel('تكلفة القطعة').fill('4.50');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog).toHaveCount(0);

  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  dialog = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await dialog.getByLabel('نوع الحركة').selectOption({ label: 'هدر (تالف أو منتهي)' });
  await dialog.getByLabel('الكمية', { exact: true }).fill('2');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog.getByText('اكتب سبب الهدر.')).toBeVisible();
  await dialog.getByLabel('السبب').fill('انتهت صلاحيته');
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(milk).toContainText('الكمية: 8');

  const waste = page.getByRole('region', { name: 'الهدر في آخر 30 يومًا' });
  await expect(waste).toContainText('حليب لتر');
  await expect(waste).toContainText('انتهت صلاحيته');
  await expect(waste).toContainText('9.00');
  await expectNothingClipped(page, 'المخزون مع الهدر');
});

test('stock count: chosen products, differences, approval @api', async ({ page }) => {
  test.slow(); // sign-up, receipt, count, approval
  await signupOwner(page, 'بقالة الجرد', 'grocery');
  await openNav(page, 'المخزون');
  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  const update = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await update.getByLabel('الكمية', { exact: true }).fill('10');
  await update.getByLabel('تكلفة القطعة').fill('4.50');
  await update.getByRole('button', { name: 'حفظ' }).click();
  await expect(milk).toContainText('الكمية: 10');

  await page.getByRole('button', { name: 'جرد المخزون' }).click();
  const start = page.getByRole('dialog', { name: 'جرد المخزون' });
  await start.getByLabel('منتجات أختارها').check();
  await start.getByLabel('حليب لتر', { exact: true }).check();
  await start.getByRole('button', { name: 'بدء الجرد' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'جرد رقم 1' })).toBeVisible();
  await expect(page.getByText('المتوقع: 10')).toBeVisible();

  await page.getByRole('button', { name: 'إرسال للاعتماد' }).click();
  await expect(page.getByText('أدخل الكمية الموجودة لكل منتج في الجرد.')).toBeVisible();
  await page.getByLabel('الموجود من حليب لتر').fill('8');
  await page.getByLabel('الموجود من حليب لتر').blur();
  await expect(page.getByText('الفرق: -2')).toBeVisible();
  await page.getByRole('button', { name: 'إرسال للاعتماد' }).click();
  await expect(page.getByText('بانتظار الاعتماد')).toBeVisible();
  await expect(page.locator('p').filter({ hasText: 'قيمة الفروقات' })).toContainText('-9.00');
  await expectNothingClipped(page, 'الجرد');
  await page.getByRole('button', { name: 'اعتماد الجرد' }).click();
  await expect(page.getByText('معتمد', { exact: true })).toBeVisible();

  await page.getByRole('link', { name: 'العودة إلى المخزون' }).click();
  await expect(milk).toContainText('الكمية: 8');
});
