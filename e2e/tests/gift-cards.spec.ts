import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M12.3 (PRD 13.6 gift cards) and M12.4 (discount codes): the owner sells a 20.00 card and makes
// a 10% code; at the till two lattes (32.00) take the code (-3.20), the card pays 20.00 and cash
// pays the 8.80 left. The card is then empty.
test.use({ serviceWorkers: 'block' });

async function openTill(page: Page): Promise<void> {
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();
}

test('a gift card and a discount code pay for a sale together @api', async ({ page }) => {
  test.slow(); // sign-up, shift, card, code, sale, lookup
  await signupOwner(page, 'مقهى الهدايا', 'cafe');
  await openTill(page);

  await openNav(page, 'بطاقات الهدايا');
  await expect(page.getByRole('heading', { level: 1, name: 'بطاقات الهدايا' })).toBeVisible();
  await expect(page.getByText('لم تُصدر بطاقات بعد.', { exact: false })).toBeVisible();
  await page.getByLabel('المبلغ بالريال').fill('0');
  await page.getByRole('button', { name: 'إصدار', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText('اكتب مبلغًا من 1 إلى 10000 ريال.');
  await page.getByLabel('المبلغ بالريال').fill('20');
  await page.getByRole('button', { name: 'إصدار', exact: true }).click();
  const issued = page.getByRole('status').filter({ hasText: 'صدرت البطاقة.' });
  await expect(issued).toContainText('20.00');
  const code = ((await issued.locator('[dir="ltr"]').first().textContent()) ?? '').replace(/\s/g, '');
  expect(code).toMatch(/^\d{12}$/);
  await expectNothingClipped(page);

  await openNav(page, 'الولاء');
  await page.getByRole('button', { name: 'إضافة رمز خصم' }).click();
  const dialog = page.getByRole('dialog', { name: 'إضافة رمز خصم' });
  await dialog.getByLabel('الرمز').fill('ten');
  await dialog.getByLabel('النسبة المئوية').fill('10');
  await dialog.getByRole('button', { name: 'إضافة', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُضيف الرمز TEN.' })).toBeVisible();
  await expectNothingClipped(page);

  await openNav(page, 'الكاشير');
  for (let i = 0; i < 2; i += 1) await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  await page.getByRole('button', { name: 'بطاقة هدية أو رمز خصم' }).click();
  await page.getByLabel('رمز الخصم').fill('NOPE');
  await page.getByRole('button', { name: 'تطبيق الرمز' }).click();
  await expect(page.getByRole('alert')).toHaveText('رمز الخصم غير صحيح.');
  await page.getByLabel('رمز الخصم').fill('ten');
  await page.getByRole('button', { name: 'تطبيق الرمز' }).click();
  await expect(page.getByText('خصم الرمز TEN').locator('..')).toContainText('3.20');
  await page.getByLabel('رقم بطاقة الهدية').fill(code);
  await page.getByRole('button', { name: 'استخدام البطاقة' }).click();
  await expect(page.getByText('من بطاقة الهدية').locator('..')).toContainText('20.00');
  await expect(page.getByText('الباقي للدفع').locator('..')).toContainText('8.80');
  await expectNothingClipped(page);
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  const receipt = page.locator('article.receipt');
  await expect(receipt).toContainText('بطاقة هدية');
  await expect(receipt).toContainText('28.80');

  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await openNav(page, 'بطاقات الهدايا');
  await page.getByLabel('رقم البطاقة').fill(code);
  await page.getByRole('button', { name: 'عرض الرصيد' }).click();
  await expect(page.getByText('مستخدمة بالكامل').first()).toBeVisible();
});

// M12.5: a sale a gift card paid can be refunded «بطاقة هدية»: the amount goes back on the card.
test('a refund to the gift card puts the amount back on it @api', async ({ page }) => {
  test.slow(); // sign-up, shift, card, sale, refund, lookup
  await signupOwner(page, 'مقهى استرجاع البطاقة', 'cafe');
  await openTill(page);
  await openNav(page, 'بطاقات الهدايا');
  await page.getByLabel('المبلغ بالريال').fill('20');
  await page.getByRole('button', { name: 'إصدار', exact: true }).click();
  const issued = page.getByRole('status').filter({ hasText: 'صدرت البطاقة.' });
  await expect(issued).toContainText('20.00');
  const code = ((await issued.locator('[dir="ltr"]').first().textContent()) ?? '').replace(/\s/g, '');

  await openNav(page, 'الكاشير');
  await page.getByRole('button', { name: /^لاتيه/ }).click(); // 16.00
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  await page.getByRole('button', { name: 'بطاقة هدية أو رمز خصم' }).click();
  await page.getByLabel('رقم بطاقة الهدية').fill(code);
  await page.getByRole('button', { name: 'استخدام البطاقة' }).click();
  await expect(page.getByText('من بطاقة الهدية').locator('..')).toContainText('16.00');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('بطاقة هدية');

  await page.getByRole('button', { name: 'استرجاع', exact: true }).click();
  await page.getByLabel('كمية لاتيه المسترجعة').fill('1');
  await page.getByLabel('سبب الاسترجاع').fill('العميل غيّر رأيه');
  const methods = page.getByRole('radiogroup', { name: 'طريقة إرجاع المبلغ' });
  await methods.getByRole('radio', { name: 'بطاقة هدية' }).click();
  await page.getByRole('button', { name: 'تأكيد الاسترجاع' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'تم الاسترجاع' })).toBeVisible();

  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await openNav(page, 'بطاقات الهدايا');
  await page.getByLabel('رقم البطاقة').fill(code);
  await page.getByRole('button', { name: 'عرض الرصيد' }).click();
  await expect(page.getByText('سارية').first()).toBeVisible();
  await expect(page.locator('main')).toContainText('20.00');
});

// Owner batch 2026-12-14: cancel a card. A reason is required; what is left goes back to the
// customer (cash here, so it leaves the drawer); the card then shows «ملغاة».
test('cancel a gift card with a reason; what is left goes back @api', async ({ page }) => {
  test.slow(); // sign-up, shift, card, cancel
  await signupOwner(page, 'مقهى إلغاء البطاقة', 'cafe');
  await openTill(page);
  await openNav(page, 'بطاقات الهدايا');
  await page.getByLabel('المبلغ بالريال').fill('20');
  await page.getByRole('button', { name: 'إصدار', exact: true }).click();
  const issued = page.getByRole('status').filter({ hasText: 'صدرت البطاقة.' });
  await expect(issued).toContainText('20.00');
  const code = ((await issued.locator('[dir="ltr"]').first().textContent()) ?? '').replace(/\s/g, '');

  await page.getByLabel('رقم البطاقة').fill(code);
  await page.getByRole('button', { name: 'عرض الرصيد' }).click();
  await page.getByRole('button', { name: 'إلغاء البطاقة', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'إلغاء البطاقة' });
  await dialog.getByRole('button', { name: 'إلغاء البطاقة وإرجاع المبلغ' }).click();
  await expect(dialog.getByRole('alert')).toHaveText('اكتب سبب إلغاء البطاقة.');
  await dialog.getByLabel('سبب الإلغاء').fill('طلب العميل');
  await expect(dialog.getByLabel('طريقة إرجاع المبلغ')).toHaveValue('cash');
  await dialog.getByRole('button', { name: 'إلغاء البطاقة وإرجاع المبلغ' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُلغيت البطاقة. أعد للعميل' })).toContainText('20.00');
  await expect(page.getByText('ملغاة').first()).toBeVisible();
  await expectNothingClipped(page);
});
