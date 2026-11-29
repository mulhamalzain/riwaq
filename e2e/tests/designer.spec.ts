import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner, showAllLinks, menuAction } from './auth-helpers';

async function openDesigner(page: Page): Promise<void> {
  await openNav(page, 'المصمّم');
  await expect(page.getByRole('heading', { level: 1, name: 'المصمّم' })).toBeVisible();
}

// PRD 18.2 #8: add field -> add stage board -> reorder -> hide -> preview -> publish ->
// visible in the generated screens -> restore an earlier version -> gone.
test('path 8: designer edits, publishes, and restores a version @api', async ({ page }) => {
  test.slow(); // one long journey: ~25 interactions plus two publishes
  await signupOwner(page, 'مقهى المصمّم', 'cafe');
  await openDesigner(page);
  const library = page.getByRole('region', { name: 'العناصر' });
  const canvas = page.getByRole('region', { name: 'المعاينة' });

  await library.getByRole('button', { name: 'طلب خارجي' }).click();
  await library.getByText('المزيد').click();
  await library.getByRole('radio', { name: 'رقم لوحة سيارة' }).click();
  await library.getByLabel('اسم الحقل').fill('رقم اللوحة');
  await library.getByRole('button', { name: '+ حقل' }).click();
  await expect(library.getByRole('button', { name: /^رقم اللوحة/ })).toBeVisible();

  const screens = page.getByRole('region', { name: 'الشاشات' });
  await screens.getByLabel('نوع الشاشة').selectOption('kanban');
  await screens.getByLabel('اسم الشاشة').fill('لوحة التجهيز');
  await screens.getByRole('button', { name: '+ شاشة' }).click();
  await expect(screens.getByText('لوحة التجهيز')).toBeVisible();

  await menuAction(page, 'رقم اللوحة', 'تحريك رقم اللوحة للأعلى');
  await menuAction(page, 'ملاحظات', 'إخفاء');
  // Live preview of the form as a cashier would see it.
  await expect(canvas.getByLabel('رقم اللوحة', { exact: true })).toBeVisible();
  await expect(canvas.getByLabel('ملاحظات', { exact: true })).toHaveCount(0);

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('إضافة حقل «رقم اللوحة» إلى «طلب خارجي»');
  await expect(dialog).toContainText('إضافة شاشة «لوحة التجهيز»');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await showAllLinks(page);
  await expect(nav.getByRole('link', { name: 'لوحة التجهيز' })).toBeVisible();
  await page.goto('/app/external_form');
  await expect(page.getByLabel('رقم اللوحة')).toBeVisible();

  // Restore the template version (1): the new field and screen disappear.
  await openDesigner(page);
  await page.getByRole('tab', { name: 'متقدم' }).click();
  await page.getByRole('region', { name: 'النسخ السابقة' }).getByRole('listitem').filter({ hasText: 'النسخة 1 ·' }).getByRole('button', { name: 'استعادة هذه النسخة' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'استعادة' }).click();
  await expect(page.getByText('تمت الاستعادة')).toBeVisible();
  await showAllLinks(page);
  await expect(nav.getByRole('link', { name: 'لوحة التجهيز' })).toHaveCount(0);
  await page.goto('/app/external_form');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.getByLabel('رقم اللوحة')).toHaveCount(0);
});

// PRD 18.2 #9: regulatory fields cannot be deleted.
test('path 9: deleting the VAT number field is refused @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الحقول النظامية', 'cafe');
  await openDesigner(page);
  await page.getByRole('region', { name: 'العناصر' }).getByRole('button', { name: 'فاتورة' }).click();
  const canvas = page.getByRole('region', { name: 'العناصر' });
  await menuAction(page, 'الرقم الضريبي', 'حذف');
  await expect(page.getByRole('alert')).toContainText('هذا الحقل مطلوب نظاميًا ولا يمكن حذفه. تستطيع إخفاءه من هذه الشاشة فقط.');
  await expect(canvas.getByRole('button', { name: /^الرقم الضريبي/ })).toBeVisible();
});
