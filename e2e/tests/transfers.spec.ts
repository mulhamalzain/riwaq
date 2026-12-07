import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.7 (PRD 13.5 «التحويلات بين الفروع»): request, send, receive with a shortage. A shop with a
// single branch sees no transfers at all. (Branches have no screen yet, so the second branch is
// created through the API from inside the signed-in page.)
test.use({ serviceWorkers: 'block' });

async function addBranch(page: Page, name: string): Promise<void> {
  const status = await page.evaluate(async (branch) => {
    const csrf = { 'X-Riwaq-CSRF': '1' };
    const refresh = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: csrf, credentials: 'same-origin' });
    const { access_token: token } = (await refresh.json()) as { access_token: string };
    const res = await fetch('/api/v1/branches', {
      method: 'POST',
      headers: { ...csrf, 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ name: branch }),
      credentials: 'same-origin',
    });
    return res.status;
  }, name);
  expect(status).toBe(201);
}

test('transfer: request, send and receive with a shortage @api', async ({ page }) => {
  test.slow(); // sign-up, a branch, receipt, transfer in three steps
  await signupOwner(page, 'بقالة الفرعين', 'grocery');
  await openNav(page, 'المخزون');
  await expect(page.getByRole('link', { name: 'التحويل بين الفروع' })).toHaveCount(0);
  await addBranch(page, 'فرع الشمال');
  await page.reload();

  const milk = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'حليب لتر', exact: true }) });
  await milk.getByRole('button', { name: 'تحديث مخزون حليب لتر' }).click();
  const receive = page.getByRole('dialog', { name: 'تحديث مخزون حليب لتر' });
  await receive.getByLabel('الكمية', { exact: true }).fill('10');
  await receive.getByRole('button', { name: 'حفظ' }).click();
  await expect(milk).toContainText('الكمية: 10');

  await page.getByRole('link', { name: 'التحويل بين الفروع' }).click();
  await page.getByRole('link', { name: 'تحويل جديد' }).click();
  await page.getByLabel('من فرع').selectOption({ label: 'الفرع الرئيسي' });
  await page.getByLabel('إلى فرع').selectOption({ label: 'فرع الشمال' });
  await page.getByRole('button', { name: 'إضافة منتج للتحويل' }).click();
  await page.getByRole('combobox', { name: 'المنتج 1', exact: true }).selectOption({ label: 'حليب لتر' });
  await page.getByLabel('كمية المنتج 1').fill('4');
  await page.getByRole('button', { name: 'طلب التحويل' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'تحويل رقم 1' })).toBeVisible();
  await expect(page.getByText('بانتظار الإرسال')).toBeVisible();

  await page.getByRole('button', { name: 'إرسال' }).click();
  await expect(page.getByText('في الطريق')).toBeVisible();
  await page.getByLabel('المستلم من حليب لتر').fill('3');
  await page.getByRole('button', { name: 'تأكيد الاستلام' }).click();
  await expect(page.getByText('مستلم', { exact: true })).toBeVisible();
  await expect(page.getByText('النقص: 1')).toBeVisible();
  await expectNothingClipped(page, 'التحويل');

  await openNav(page, 'المخزون');
  await expect(milk).toContainText('الكمية: 6');
  await page.getByRole('combobox', { name: 'الفرع', exact: true }).selectOption({ label: 'فرع الشمال' });
  await expect(milk).toContainText('الكمية: 3');
});

test('transfer: cancel after sending returns the goods @api', async ({ page }) => {
  test.slow(); // sign-up, a branch, receipt, transfer, cancel
  await signupOwner(page, 'بقالة إلغاء التحويل', 'grocery');
  await addBranch(page, 'فرع الجنوب');
  await openNav(page, 'المخزون');
  const tuna = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'تونة', exact: true }) });
  await tuna.getByRole('button', { name: 'تحديث مخزون تونة' }).click();
  await page.getByRole('dialog', { name: 'تحديث مخزون تونة' }).getByLabel('الكمية', { exact: true }).fill('10');
  await page.getByRole('dialog', { name: 'تحديث مخزون تونة' }).getByRole('button', { name: 'حفظ' }).click();
  await expect(tuna).toContainText('الكمية: 10');

  await page.goto('/transfers/new');
  await page.getByLabel('من فرع').selectOption({ label: 'الفرع الرئيسي' });
  await page.getByLabel('إلى فرع').selectOption({ label: 'فرع الجنوب' });
  await page.getByRole('button', { name: 'إضافة منتج للتحويل' }).click();
  await page.getByRole('combobox', { name: 'المنتج 1', exact: true }).selectOption({ label: 'تونة' });
  await page.getByLabel('كمية المنتج 1').fill('4');
  await page.getByRole('button', { name: 'طلب التحويل' }).click();
  await page.getByRole('button', { name: 'إرسال' }).click();
  await expect(page.getByText('في الطريق')).toBeVisible();

  await page.getByRole('button', { name: 'إلغاء التحويل', exact: true }).click();
  const cancel = page.getByRole('dialog', { name: 'إلغاء التحويل' });
  await cancel.getByLabel('سبب الإلغاء').fill('السيارة لم تتحرك');
  await cancel.getByRole('button', { name: 'تأكيد الإلغاء' }).click();
  await expect(page.getByText('ملغى', { exact: true })).toBeVisible();
  await expect(page.getByText('سبب الإلغاء: السيارة لم تتحرك')).toBeVisible();
  await openNav(page, 'المخزون');
  await expect(tuna).toContainText('الكمية: 10');
});
