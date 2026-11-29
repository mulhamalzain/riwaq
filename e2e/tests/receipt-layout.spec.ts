import { expect, test } from '@playwright/test';
import { openNav, signupOwner, openDesignerTab } from './auth-helpers';

// M7.7b (PRD 9.4): the owner shapes the receipt in the designer; legal fields always stay.
test.use({ serviceWorkers: 'block' });

test('designer receipt settings: hidden branch, footer message and review QR @api', async ({ page }) => {
  test.slow(); // sign-up + designer publish + shift + sale
  await signupOwner(page, 'مقهى الإيصال', 'cafe');
  await openNav(page, 'المصمّم');
  await openDesignerTab(page, 'الكاشير والإيصال');
  const panel = page.getByRole('region', { name: 'الإيصال' });
  await panel.getByRole('checkbox', { name: 'اسم الفرع' }).uncheck();
  await panel.getByLabel('رسالة أسفل الإيصال').fill('شكرًا لزيارتكم');
  const url = panel.getByLabel('رابط التقييم (يظهر رمزًا في الإيصال)');
  await url.fill('http://example.com');
  await url.blur();
  await expect(page.getByText('الرابط غير صالح. انسخ رابط صفحة التقييم كاملًا من المتصفح، ويجب أن يكون رابطًا آمنًا.')).toBeVisible();
  await url.fill('https://example.com/review');
  await url.blur();

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('تعديل شكل الإيصال');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  const receipt = page.locator('article.receipt');
  await expect(receipt).toContainText('شكرًا لزيارتكم');
  await expect(receipt.getByRole('img', { name: 'رمز التقييم' })).toBeVisible();
  await expect(receipt).not.toContainText('الفرع الرئيسي');
  await expect(receipt).toContainText('رقم الفاتورة');
});
