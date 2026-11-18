import { expect, test, type Page } from '@playwright/test';
import { signupOwner } from './auth-helpers';

async function openDesigner(page: Page): Promise<void> {
  await page.getByRole('navigation', { name: 'القائمة الرئيسية' }).getByRole('link', { name: 'المصمّم' }).click();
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
  await canvas.getByLabel('نوع الحقل').selectOption('plate_sa');
  await canvas.getByLabel('اسم الحقل').fill('رقم اللوحة');
  await canvas.getByRole('button', { name: '+ حقل' }).click();
  await expect(canvas.getByRole('button', { name: /^رقم اللوحة/ })).toBeVisible();

  await library.getByLabel('نوع الشاشة').selectOption('kanban');
  await library.getByLabel('اسم الشاشة').fill('لوحة التجهيز');
  await library.getByRole('button', { name: '+ شاشة' }).click();
  await expect(library.getByText('لوحة التجهيز')).toBeVisible();

  await canvas.getByRole('button', { name: 'تحريك رقم اللوحة للأعلى' }).click();
  await canvas.getByRole('listitem').filter({ hasText: 'ملاحظات' }).getByRole('button', { name: 'إخفاء' }).click();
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
  await expect(nav.getByRole('link', { name: 'لوحة التجهيز' })).toBeVisible();
  await page.goto('/app/external_form');
  await expect(page.getByLabel('رقم اللوحة')).toBeVisible();

  // Restore the template version (1): the new field and screen disappear.
  await openDesigner(page);
  await library.getByRole('listitem').filter({ hasText: 'النسخة 1 ·' }).getByRole('button', { name: 'استعادة هذه النسخة' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'استعادة' }).click();
  await expect(page.getByText('تمت الاستعادة')).toBeVisible();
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
  const canvas = page.getByRole('region', { name: 'المعاينة' });
  await canvas.getByRole('listitem').filter({ hasText: 'الرقم الضريبي' }).getByRole('button', { name: 'حذف' }).click();
  await expect(page.getByRole('alert')).toContainText('هذا الحقل مطلوب نظاميًا ولا يمكن حذفه. تستطيع إخفاءه من هذه الشاشة فقط.');
  await expect(canvas.getByRole('button', { name: /^الرقم الضريبي/ })).toBeVisible();
});
