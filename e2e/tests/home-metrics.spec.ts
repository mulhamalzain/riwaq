import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M7.7d (PRD 9.4): home metrics are real numbers, chosen and ordered in the designer.
test.use({ serviceWorkers: 'block' });

test('home shows real metrics in the order chosen in the designer @api', async ({ page }) => {
  test.slow(); // sign-up + shift + sale + designer publish
  await signupOwner(page, 'مقهى المؤشرات', 'cafe');
  await expect(page.getByText('سيظهر هنا ملخص مبيعاتك بعد أول عملية بيع.')).toBeVisible();
  // Stock is real information even before the first sale, so it stays visible.
  await expect(page.getByRole('region', { name: 'مؤشرات اليوم' }).getByRole('heading', { level: 2 })).toHaveText(['منتجات قاربت على النفاد']);

  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await nav.getByRole('link', { name: 'الكاشير' }).click();
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  const latte = page.getByRole('button', { name: /^لاتيه/ });
  await latte.click();
  await latte.click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.getByText('تمت عملية البيع')).toBeVisible();

  await nav.getByRole('link', { name: 'الرئيسية' }).click();
  const main = page.getByRole('region', { name: 'مؤشرات اليوم' });
  await expect(main.getByRole('heading', { level: 2 })).toHaveText(['مبيعات اليوم', 'مقارنة بأمس', 'الأكثر مبيعًا اليوم', 'منتجات قاربت على النفاد']);
  await expect(main.getByText('عدد العمليات: 1')).toBeVisible();
  await expect(main.getByRole('list', { name: 'الأكثر مبيعًا اليوم' })).toContainText('لاتيه');

  await nav.getByRole('link', { name: 'المصمّم' }).click();
  const panel = page.getByRole('region', { name: 'الرئيسية' });
  await panel.getByRole('checkbox', { name: 'مقارنة بأمس' }).uncheck();
  await panel.getByRole('button', { name: 'تحريك منتجات قاربت على النفاد للأعلى' }).click();
  await panel.getByRole('button', { name: 'تحريك منتجات قاربت على النفاد للأعلى' }).click();
  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('تعديل مؤشرات الرئيسية');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  await nav.getByRole('link', { name: 'الرئيسية' }).click();
  await expect(page.getByRole('region', { name: 'مؤشرات اليوم' }).getByRole('heading', { level: 2 })).toHaveText(['منتجات قاربت على النفاد', 'مبيعات اليوم', 'الأكثر مبيعًا اليوم']);
});
