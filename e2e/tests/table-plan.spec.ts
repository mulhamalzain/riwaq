import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M10.7 (PRD 13.8): the owner arranges the tables: place, shape and seats; two tables never
// share a place. In table mode the menu marks «الطاولات», not «الكاشير».
test.use({ serviceWorkers: 'block' });

test('arrange tables on the plan @api', async ({ page }) => {
  test.slow(); // sign-up and several saves
  await signupOwner(page, 'مطعم الترتيب', 'restaurant');
  await openNav(page, 'الطاولات');
  await page.getByRole('button', { name: 'ترتيب الطاولات' }).click();

  const editor = page.getByRole('region', { name: 'تعديل الطاولة' });
  await page.getByRole('button', { name: 'اختيار طاولة 1' }).click();
  await editor.getByLabel('العمود').selectOption('5');
  await editor.getByLabel('الصف').selectOption('3');
  await editor.getByLabel('الشكل').selectOption({ label: 'دائرية' });
  await editor.getByLabel('عدد المقاعد').fill('6');
  await editor.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظت طاولة 1.' })).toBeVisible();

  await page.getByRole('button', { name: 'اختيار طاولة 2' }).click();
  await editor.getByLabel('العمود').selectOption('5');
  await editor.getByLabel('الصف').selectOption('3');
  await editor.getByRole('button', { name: 'حفظ' }).click();
  await expect(editor.getByRole('alert')).toHaveText('في هذا المكان طاولة أخرى.');
  await expectNothingClipped(page, 'table plan');

  await page.reload();
  await page.getByRole('button', { name: 'ترتيب الطاولات' }).click();
  await page.getByRole('button', { name: 'اختيار طاولة 1' }).click();
  await expect(editor.getByLabel('العمود')).toHaveValue('5');
  await expect(editor.getByLabel('الصف')).toHaveValue('3');
  await expect(editor.getByLabel('عدد المقاعد')).toHaveValue('6');
  await page.getByRole('button', { name: 'تم' }).click();

  // Table mode belongs to «الطاولات» in the menu.
  await page.getByRole('link', { name: /^طاولة 2/ }).click();
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await expect(nav.locator('a[href="/tables"][aria-current="page"]')).toHaveCount(1);
  await expect(nav.locator('a[href="/pos"][aria-current="page"]')).toHaveCount(0);
});
