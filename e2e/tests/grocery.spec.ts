import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 5, part a (M9.5a): a grocery sells by barcode and by the kilo. The barcode reader
// types the code quickly and presses Enter; the cashier does not need to click the search box.
test.use({ serviceWorkers: 'block' });

/** A barcode reader: every key and Enter in the same moment, sent to the focused element. */
async function scan(page: Page, code: string): Promise<void> {
  await page.evaluate((keys) => {
    const target = document.activeElement ?? document.body;
    for (const key of [...keys, 'Enter']) {
      target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
    }
  }, code);
}

test('path 5a: barcode and weight sale @api', async ({ page }) => {
  test.slow(); // sign-up, product edit, shift, sale
  await signupOwner(page, 'بقالة المسار', 'grocery');

  // The owner gives milk its barcode, and marks apples as sold by the kilo.
  await openNav(page, 'المنتجات');
  await page.getByRole('link', { name: 'حليب لتر' }).click();
  await page.getByText('خيارات إضافية').click();
  await page.getByLabel('الباركود').fill('6281000000011');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name: 'حليب لتر' })).toBeVisible();
  await page.getByRole('main').getByRole('link', { name: 'إضافة منتج' }).first().click();
  await page.getByLabel('اسم المنتج').fill('تفاح');
  await page.getByLabel('السعر').fill('9');
  await page.getByLabel('يُباع بالوزن، وسعره للكيلو').check();
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name: 'تفاح' })).toBeVisible();

  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();

  // Weight: the price is per kilo; the cashier types the weight shown on the scale.
  await expect(page.getByRole('button', { name: /^تفاح/ })).toContainText('للكيلو');
  const tomato = page.getByRole('button', { name: /^طماطم/ });
  await expect(tomato).toContainText('للكيلو');
  await tomato.click();
  const weigh = page.getByRole('dialog', { name: 'وزن طماطم' });
  await weigh.getByLabel('الوزن بالكيلو').fill('0');
  await weigh.getByRole('button', { name: 'إضافة' }).click();
  await expect(weigh.getByText('أدخل وزنًا أكبر من صفر.')).toBeVisible();
  await weigh.getByLabel('الوزن بالكيلو').fill('1.25');
  await expect(weigh.getByText('6.25')).toBeVisible();
  await weigh.getByRole('button', { name: 'إضافة' }).click();
  await expect(weigh).toHaveCount(0);

  // Barcode reader: the whole code then Enter within milliseconds, with nothing focused. Sent as
  // one burst inside the page: Playwright's own typing slows past 50 ms per key when six
  // browsers run at once (measured 62-120 ms), which is a person typing, not a reader.
  await page.locator('body').click({ position: { x: 1, y: 1 } });
  await scan(page, '6281000000011');
  await expect(page.getByRole('status').filter({ hasText: 'أُضيف: حليب لتر' })).toBeVisible();
  await scan(page, '9999999999999');
  await expect(page.getByRole('status').filter({ hasText: 'لا يوجد منتج بهذا الباركود: 9999999999999' })).toBeVisible();
  // A person can type the barcode in the search box and press Enter.
  await page.getByRole('searchbox').fill('6281000000011');
  await page.getByRole('searchbox').press('Enter');
  await expect(page.getByRole('searchbox')).toHaveValue('');

  const cart = page.getByRole('region', { name: 'السلة' });
  if (!(await cart.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await expect(cart.getByText('1.250 كجم')).toBeVisible();
  await expect(cart.getByText('حليب لتر')).toBeVisible();
  await expect(cart.getByLabel('الكمية 2')).toBeVisible(); // reader + typed
  await expect(cart).toContainText('18.25'); // 6.25 + 2 x 6.00
  await expectNothingClipped(page, 'grocery cart');
  await cart.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  const receipt = page.locator('article.receipt');
  await expect(receipt).toContainText('طماطم');
  await expect(receipt).toContainText('1.250');
  await expect(receipt).toContainText('18.25');
});

// PRD 18.2 path 5, part b (M9.5b): an item that expires soon shows on the home screen.
test('path 5b: expiry alert on the home screen @api', async ({ page }) => {
  test.slow(); // sign-up and a form
  await signupOwner(page, 'بقالة الصلاحية', 'grocery');
  await expect(page.getByText(/ينتهي خلال|تنتهي خلال/)).toHaveCount(0); // nothing yet: no card
  await openNav(page, 'متابعة الصلاحية');
  await page.getByRole('link', { name: 'صنف جديد' }).click();
  await page.getByLabel('اسم الصنف').fill('زبادي');
  const [yyyy, mm, dd] = new Date(Date.now() + (3 + 48) * 3600_000).toISOString().slice(0, 10).split('-'); // in 2 days, Riyadh
  const when = page.getByRole('group', { name: 'تاريخ الانتهاء' });
  await when.getByLabel('اليوم').selectOption(String(Number(dd)));
  await when.getByLabel('الشهر').selectOption(mm!);
  await when.getByLabel('السنة').fill(yyyy!);
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('cell', { name: 'زبادي' })).toBeVisible();

  await openNav(page, 'الرئيسية');
  const alert = page.getByRole('region', { name: 'تنبيه الصلاحية' });
  await expect(alert).toContainText('صنف واحد انتهت صلاحيته أو تنتهي خلال 7 أيام.');
  await alert.getByRole('link', { name: 'عرض الأصناف' }).click();
  await expect(page).toHaveURL(/\/app\/expiry_list$/);
});
