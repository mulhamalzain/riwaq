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
  await signupOwner(page, 'حلاق بلا مخزون', 'barber');
  await showAllLinks(page);
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await expect(nav.getByRole('link', { name: 'الخدمات', exact: true })).toBeVisible();
  await expect(nav.getByRole('link', { name: 'المخزون', exact: true })).toHaveCount(0);
});
