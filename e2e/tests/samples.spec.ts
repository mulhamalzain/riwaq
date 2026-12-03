import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M9.8a (PRD 11.1): the starter items go in one tap («حذف كل المنتجات النموذجية»), with «تراجع».
test.use({ serviceWorkers: 'block' });

test('delete all starter items in one tap, then undo @api', async ({ page }) => {
  test.slow(); // sign-up and two list reloads
  await signupOwner(page, 'مقهى الأمثلة', 'cafe');
  await openNav(page, 'المنتجات');
  await expect(page.getByRole('link', { name: 'لاتيه', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'حذف كل المنتجات النموذجية' }).click();
  const confirm = page.getByRole('dialog', { name: 'حذف كل المنتجات النموذجية؟' });
  await confirm.getByRole('button', { name: 'حذف', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُذف 14 من المنتجات النموذجية.' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'لاتيه', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'حذف كل المنتجات النموذجية' })).toHaveCount(0);
  await page.getByRole('button', { name: 'تراجع' }).click();
  await expect(page.getByRole('link', { name: 'لاتيه', exact: true })).toBeVisible();
});
