import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.6 (PRD 13.5): a grocery adds a supplier, orders goods, receives part of them, receives the
// rest, and pays part of the bill. Stock and what is owed follow.
test.use({ serviceWorkers: 'block' });

test('purchases: supplier, order, partial receipt, payment @api', async ({ page }) => {
  test.slow(); // sign-up and six saves
  await signupOwner(page, 'بقالة المشتريات', 'grocery');
  await openNav(page, 'المخزون');
  await page.getByRole('link', { name: 'المشتريات والموردون' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'المشتريات' })).toBeVisible();

  await page.getByRole('button', { name: 'إضافة مورّد' }).click();
  const add = page.getByRole('dialog', { name: 'إضافة مورّد' });
  await add.getByLabel('اسم المورّد').fill('مؤسسة الألبان');
  await add.getByLabel('الجوال').fill('0551234567');
  await add.getByRole('button', { name: 'حفظ' }).click();
  await expect(add).toHaveCount(0);

  await page.getByRole('link', { name: 'طلب شراء جديد' }).click();
  await page.getByLabel('المورّد').selectOption({ label: 'مؤسسة الألبان' });
  await page.getByRole('button', { name: 'إضافة منتج للطلب' }).click();
  await page.getByRole('combobox', { name: 'المنتج 1', exact: true }).selectOption({ label: 'حليب لتر' });
  await page.getByLabel('كمية المنتج 1').fill('20');
  await page.getByLabel('تكلفة الوحدة للمنتج 1').fill('5.50');
  await page.getByRole('button', { name: 'حفظ الطلب' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'طلب شراء رقم 1' })).toBeVisible();
  await expect(page.locator('p').filter({ hasText: 'المتبقي للمورّد' })).toContainText('110.00');

  await page.getByLabel('المستلم الآن من حليب لتر').fill('8');
  await page.getByRole('button', { name: 'تسجيل الاستلام' }).click();
  await expect(page.getByText('مستلم جزئيًا')).toBeVisible();
  await expect(page.getByText('المستلم: 8 من 20')).toBeVisible();
  await expectNothingClipped(page, 'طلب الشراء');

  await page.getByLabel('المستلم الآن من حليب لتر').fill('13');
  await page.getByRole('button', { name: 'تسجيل الاستلام' }).click();
  await expect(page.getByText('الكمية المستلمة أكثر من المتبقي في الطلب.')).toBeVisible();
  await page.getByLabel('المستلم الآن من حليب لتر').fill('12');
  await page.getByRole('button', { name: 'تسجيل الاستلام' }).click();
  await expect(page.getByText('مستلم بالكامل')).toBeVisible();

  await page.getByLabel('مبلغ الدفعة').fill('60');
  await page.getByRole('button', { name: 'تسجيل الدفعة' }).click();
  await expect(page.locator('p').filter({ hasText: 'المتبقي للمورّد' })).toContainText('50.00');

  await page.getByRole('link', { name: 'العودة إلى المشتريات' }).click();
  await expect(page.getByRole('region', { name: 'الموردون' })).toContainText('50.00');
  await openNav(page, 'المخزون');
  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await expect(milk).toContainText('الكمية: 20');
});

test('purchase order: cancel before receipt with a reason @api', async ({ page }) => {
  test.slow(); // sign-up, supplier, order, cancel
  await signupOwner(page, 'بقالة إلغاء الطلب', 'grocery');
  await page.goto('/purchases');
  await page.getByRole('button', { name: 'إضافة مورّد' }).click();
  await page.getByRole('dialog', { name: 'إضافة مورّد' }).getByLabel('اسم المورّد').fill('مؤسسة التمور');
  await page.getByRole('dialog', { name: 'إضافة مورّد' }).getByRole('button', { name: 'حفظ' }).click();
  await page.getByRole('link', { name: 'طلب شراء جديد' }).click();
  await page.getByLabel('المورّد').selectOption({ label: 'مؤسسة التمور' });
  await page.getByRole('button', { name: 'إضافة منتج للطلب' }).click();
  await page.getByRole('combobox', { name: 'المنتج 1', exact: true }).selectOption({ label: 'تونة' });
  await page.getByLabel('كمية المنتج 1').fill('10');
  await page.getByLabel('تكلفة الوحدة للمنتج 1').fill('7');
  await page.getByRole('button', { name: 'حفظ الطلب' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'طلب شراء رقم 1' })).toBeVisible();

  await page.getByRole('button', { name: 'إلغاء الطلب', exact: true }).click();
  const cancel = page.getByRole('dialog', { name: 'إلغاء الطلب' });
  await cancel.getByRole('button', { name: 'تأكيد الإلغاء' }).click();
  await expect(cancel.getByText('اكتب سبب الإلغاء.')).toBeVisible();
  await cancel.getByLabel('سبب الإلغاء').fill('المورّد لم يؤكد');
  await cancel.getByRole('button', { name: 'تأكيد الإلغاء' }).click();
  await expect(cancel).toHaveCount(0);
  await expect(page.getByText('ملغى', { exact: true })).toBeVisible();
  await expect(page.getByText('سبب الإلغاء: المورّد لم يؤكد')).toBeVisible();
  await expect(page.getByRole('button', { name: 'تسجيل الاستلام' })).toHaveCount(0);
  await page.getByRole('link', { name: 'العودة إلى المشتريات' }).click();
  await expect(page.getByRole('region', { name: 'الموردون' })).toContainText('0.00');
});
