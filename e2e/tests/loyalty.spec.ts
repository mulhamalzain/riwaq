import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M12.1 (PRD 13.6, 13.2): the owner turns points on; a known customer earns points on a sale and
// pays part of the next one with them. M12.2 / PRD 18.2 path 19: six stamps, then a free one.
test.use({ serviceWorkers: 'block' });

async function addCustomer(page: Page, name: string): Promise<void> {
  await openNav(page, 'العملاء');
  await page.getByRole('main').getByRole('link', { name: 'إضافة عميل' }).first().click();
  await page.getByLabel('اسم العميل').fill(name);
  await page.getByLabel('رقم الجوال').fill('0551234567');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name })).toBeVisible();
}

async function openTill(page: Page): Promise<void> {
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();
}

async function startPaying(page: Page, product: RegExp, times: number): Promise<void> {
  for (let i = 0; i < times; i += 1) await page.getByRole('button', { name: product }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
}

test('points: earn on a sale, then pay part of the next one with them @api', async ({ page }) => {
  test.slow(); // sign-up, settings, customer, shift, two sales
  await signupOwner(page, 'بقالة النقاط', 'grocery');
  await openNav(page, 'الولاء');
  await expect(page.getByRole('heading', { level: 1, name: 'الولاء' })).toBeVisible();
  await expectNothingClipped(page);
  await page.getByLabel('تفعيل النقاط').check();
  await page.getByLabel('قيمة النقطة بالهللة').fill('10');
  await expect(page.getByText('قيمة 100 نقطة:')).toContainText('10.00');
  await page.getByRole('button', { name: 'حفظ', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظ. النقاط مفعّلة.' })).toBeVisible();

  await addCustomer(page, 'أبو فهد');
  await openTill(page);
  await startPaying(page, /^حليب لتر/, 5); // 30.00 -> 30 points = 3.00
  await page.getByLabel('العميل (يكسب نقاطًا)').selectOption({ label: 'أبو فهد' });
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('حليب لتر');

  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await startPaying(page, /^حليب لتر/, 1); // 6.00
  await page.getByLabel('العميل (يكسب نقاطًا)').selectOption({ label: 'أبو فهد' });
  await expect(page.getByText('رصيده 30 نقطة')).toBeVisible();
  await page.getByLabel('الدفع بالنقاط').check();
  await expect(page.getByText('الباقي بعد النقاط').locator('..')).toContainText('3.00');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('نقاط');

  await openNav(page, 'العملاء');
  await page.getByRole('link', { name: 'أبو فهد' }).click();
  // 30 - 30 used + 3 earned on the 3.00 paid in cash.
  await expect(page.getByRole('region', { name: 'نقاط الولاء' })).toContainText('رصيده 3 نقاط');
});

test('path 19: six stamps, then the seventh is free @api', async ({ page }) => {
  test.slow(); // sign-up, stamp card, customer, shift, two sales
  await signupOwner(page, 'مقهى الأختام', 'cafe');
  await openNav(page, 'الولاء');
  await page.getByRole('button', { name: 'إضافة بطاقة أختام' }).click();
  const dialog = page.getByRole('dialog', { name: 'إضافة بطاقة أختام' });
  await dialog.getByLabel('المنتج أو الفئة').selectOption({ label: 'لاتيه' });
  await expect(dialog.getByLabel('عدد الأختام لاكتمال البطاقة')).toHaveValue('6');
  await dialog.getByRole('button', { name: 'إضافة', exact: true }).click();
  const card = 'كل 6 من «لاتيه» والتالي مجانًا';
  await expect(page.getByRole('status').filter({ hasText: `أُضيفت البطاقة: ${card}` })).toBeVisible();
  await expectNothingClipped(page);

  await addCustomer(page, 'أم سلمان');
  await openTill(page);
  await startPaying(page, /^لاتيه/, 6);
  await page.getByLabel('العميل (يكسب نقاطًا)').selectOption({ label: 'أم سلمان' });
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('لاتيه');

  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await startPaying(page, /^لاتيه/, 1);
  await page.getByLabel('العميل (يكسب نقاطًا)').selectOption({ label: 'أم سلمان' });
  await page.getByLabel(`استبدال المكافأة: ${card}`).check();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('لاتيه');

  await openNav(page, 'العملاء');
  await page.getByRole('link', { name: 'أم سلمان' }).click();
  await expect(page.getByRole('region', { name: 'نقاط الولاء' })).toContainText('0 من 6 أختام');
});
