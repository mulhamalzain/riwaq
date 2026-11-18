import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// PRD 14: VAT number -> signed simplified invoice with QR on the receipt; the home card
// never claims ZATCA approval (PRD 2.2).
test('VAT number enables signed invoices with a QR on the receipt @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الفوترة', 'cafe');
  const card = page.getByRole('heading', { name: 'الفوترة الإلكترونية' }).locator('../..');
  await expect(card).toContainText('أضف الرقم الضريبي لتفعيل الفوترة الإلكترونية.');

  await page.getByLabel('الرقم الضريبي').fill('123');
  await page.getByRole('button', { name: 'حفظ الرقم الضريبي' }).click();
  await expect(page.getByRole('alert')).toHaveText('الرقم الضريبي غير صحيح. يتكوّن من 15 رقمًا ويبدأ وينتهي بالرقم 3.');
  await page.getByLabel('الرقم الضريبي').fill('310000000000003');
  await page.getByRole('button', { name: 'حفظ الرقم الضريبي' }).click();
  await expect(card).toContainText('قيد الاعتماد');
  await expect(page.getByText('متوافق مع الهيئة')).toHaveCount(0);

  await page.getByRole('navigation', { name: 'القائمة الرئيسية' }).getByRole('link', { name: 'الكاشير' }).click();
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();

  const receipt = page.locator('article.receipt');
  await expect(receipt).toContainText('310000000000003');
  const qr = receipt.getByRole('img', { name: 'رمز التحقق من الفاتورة' });
  await expect(qr).toBeVisible();
  await expect(qr.locator('svg')).toHaveCount(1);
});
