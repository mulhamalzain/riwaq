import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.5 (PRD 13.5 «أوامر الإنتاج»): a bakery makes bread in batches. The batch takes the flour
// out and adds the bread; the bread is then sold from its own stock.
test.use({ serviceWorkers: 'block' });

test('production: a batch takes ingredients and adds the product @api', async ({ page }) => {
  test.slow(); // sign-up, a new product, stock, recipe, batch
  await signupOwner(page, 'مخبز الدفعات', 'bakery');
  await openNav(page, 'المنتجات');
  await page.getByRole('main').getByRole('link', { name: 'إضافة منتج' }).first().click();
  await page.getByLabel('اسم المنتج').fill('دقيق');
  await page.getByLabel('السعر').fill('0');
  await page.getByLabel('يُباع بالوزن، وسعره للكيلو').check();
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name: 'دقيق' })).toBeVisible();

  await openNav(page, 'المخزون');
  await page.getByRole('button', { name: 'تحديث مخزون دقيق' }).click();
  const flour = page.getByRole('dialog', { name: 'تحديث مخزون دقيق' });
  await flour.getByLabel('الكمية بالكيلو').fill('10');
  await flour.getByLabel('تكلفة الكيلو').fill('3');
  await flour.getByRole('button', { name: 'حفظ' }).click();
  await expect(flour).toHaveCount(0);

  await openNav(page, 'الوصفات');
  await page.getByRole('link', { name: 'وصفة خبز تميس' }).click();
  await page.getByRole('button', { name: 'إضافة مكوّن' }).click();
  await page.getByRole('combobox', { name: 'المكوّن 1', exact: true }).selectOption({ label: 'دقيق' });
  await page.getByLabel('كمية المكوّن 1').fill('100');
  await page.getByRole('combobox', { name: 'وحدة المكوّن 1', exact: true }).selectOption({ label: 'جرام' });
  await page.getByLabel('يُحضَّر دفعات مسبقًا').check();
  await page.getByRole('button', { name: 'حفظ الوصفة' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظت الوصفة.' })).toBeVisible();

  await page.getByRole('link', { name: 'العودة إلى الوصفات' }).click();
  await page.getByRole('button', { name: 'إنتاج دفعة من خبز تميس' }).click();
  const batch = page.getByRole('dialog', { name: 'إنتاج دفعة من خبز تميس' });
  await batch.getByLabel('الكمية المنتجة').fill('20');
  await batch.getByRole('button', { name: 'إنتاج' }).click();
  await expect(batch).toHaveCount(0);
  await expect(page.getByRole('status').filter({ hasText: 'أُنتجت الدفعة رقم 1.' })).toBeVisible();
  const made = page.getByRole('region', { name: 'آخر دفعات الإنتاج' });
  await expect(made).toContainText('خبز تميس');
  await expect(made).toContainText('6.00');
  await expectNothingClipped(page, 'الوصفات مع الإنتاج');

  await openNav(page, 'المخزون');
  const bread = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'خبز تميس', exact: true }) });
  await expect(bread).toContainText('الكمية: 20');
  const flourRow = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'دقيق', exact: true }) });
  await expect(flourRow).toContainText('8.000 كيلو');
});
