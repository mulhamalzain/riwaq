import { expect, test, type Locator } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.9 (PRD 13.5): receiving with an expiry date records a batch; the stock card shows the
// nearest expiry, and a sale takes the batch that expires first.
test.use({ serviceWorkers: 'block' });

function riyadhDay(offset: number): { day: string; month: string; year: string; shown: string } {
  const d = new Date(Date.now() + 3 * 3600_000 + offset * 86_400_000);
  const day = String(d.getUTCDate()).padStart(2, '0');
  const month = String(d.getUTCMonth() + 1).padStart(2, '0');
  const year = String(d.getUTCFullYear());
  return { day, month, year, shown: `${day}/${month}/${year}` };
}

async function receive(dialog: Locator, qty: string, offset: number, lot: string): Promise<void> {
  const when = riyadhDay(offset);
  await dialog.getByLabel('الكمية', { exact: true }).fill(qty);
  await dialog.getByRole('combobox', { name: 'اليوم', exact: true }).selectOption(when.day);
  await dialog.getByRole('combobox', { name: 'الشهر', exact: true }).selectOption(when.month);
  await dialog.getByRole('textbox', { name: 'السنة', exact: true }).fill(when.year);
  await dialog.getByLabel('رقم الدفعة (اختياري)').fill(lot);
  await dialog.getByRole('button', { name: 'حفظ' }).click();
  await expect(dialog).toHaveCount(0);
}

test('batches: nearest expiry shown on the stock card @api', async ({ page }) => {
  test.slow(); // sign-up and two receipts
  await signupOwner(page, 'بقالة الدفعات', 'grocery');
  await openNav(page, 'المخزون');
  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  await receive(page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' }), '5', 10, 'A');
  await expect(milk).toContainText(`أقرب انتهاء: ${riyadhDay(10).shown}`);

  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  await receive(page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' }), '5', 3, 'B');
  await expect(milk).toContainText('الكمية: 10');
  await expect(milk).toContainText(`أقرب انتهاء: ${riyadhDay(3).shown}`);
  await expectNothingClipped(page, 'المخزون مع الدفعات');
});
