import { expect, test } from '@playwright/test';
import { openNav, showAllLinks, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.4 (PRD 13.5 «الوصفات»): a restaurant writes what a dish is made of; the screen shows the
// dish's cost from its ingredients. Shops that do not cook (a grocery) have no recipes screen.
test.use({ serviceWorkers: 'block' });

test('recipe: ingredients, units and computed cost @api', async ({ page }) => {
  test.slow(); // sign-up, a new product, its cost, the recipe
  await signupOwner(page, 'مطعم الوصفات', 'restaurant');

  // The ingredient is a product of the shop, sold by weight, with a cost per kilo.
  await openNav(page, 'المنتجات');
  await page.getByRole('main').getByRole('link', { name: 'إضافة منتج' }).first().click();
  await page.getByLabel('اسم المنتج').fill('لحم مفروم');
  await page.getByLabel('السعر').fill('0');
  await page.getByLabel('يُباع بالوزن، وسعره للكيلو').check();
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name: 'لحم مفروم' })).toBeVisible();
  await openNav(page, 'المخزون');
  await page.getByRole('button', { name: 'تحديث مخزون لحم مفروم' }).click();
  const cost = page.getByRole('dialog', { name: 'تحديث مخزون لحم مفروم' });
  await cost.getByLabel('تكلفة الكيلو').fill('60');
  await cost.getByRole('button', { name: 'حفظ' }).click();
  await expect(cost).toHaveCount(0);

  await openNav(page, 'الوصفات');
  await expect(page.getByRole('heading', { level: 1, name: 'الوصفات' })).toBeVisible();
  await page.getByRole('link', { name: 'وصفة كباب لحم' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'وصفة كباب لحم' })).toBeVisible();
  await page.getByRole('button', { name: 'إضافة مكوّن' }).click();
  await page.getByRole('combobox', { name: 'المكوّن 1', exact: true }).selectOption({ label: 'لحم مفروم' });
  await page.getByLabel('كمية المكوّن 1').fill('200');
  await page.getByRole('combobox', { name: 'وحدة المكوّن 1', exact: true }).selectOption({ label: 'جرام' });
  await page.getByRole('button', { name: 'حفظ الوصفة' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظت الوصفة.' })).toBeVisible();
  await expect(page.locator('p').filter({ hasText: 'تكلفة الوصفة' })).toContainText('12.00');
  await expectNothingClipped(page, 'الوصفة');

  await page.getByRole('link', { name: 'العودة إلى الوصفات' }).click();
  await expect(page.getByRole('listitem').filter({ hasText: 'كباب لحم' })).toContainText('12.00');
});

test('a grocery has no recipes screen @api', async ({ page }) => {
  await signupOwner(page, 'بقالة بلا وصفات', 'grocery');
  await showAllLinks(page);
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await expect(nav.getByRole('link', { name: 'المخزون', exact: true })).toBeVisible();
  await expect(nav.getByRole('link', { name: 'الوصفات', exact: true })).toHaveCount(0);
});
