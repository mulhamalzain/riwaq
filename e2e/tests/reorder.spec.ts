import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.8 (PRD 13.5): the reorder suggestion from average sales, grouped by supplier, with
// «أرسل الطلب للمورّد عبر واتساب» (a wa.me link, no API). The history (a purchase, a receipt and
// a sale) is prepared through the API from inside the signed-in page.
test.use({ serviceWorkers: 'block' });

async function prepare(page: Page): Promise<void> {
  const ok = await page.evaluate(async () => {
    const csrf = { 'X-Riwaq-CSRF': '1' };
    const refresh = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: csrf, credentials: 'same-origin' });
    const { access_token: token } = (await refresh.json()) as { access_token: string };
    const call = async (path: string, body?: unknown) => {
      const res = await fetch(`/api/v1${path}`, {
        method: body === undefined ? 'GET' : 'POST',
        headers: { ...csrf, 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: body === undefined ? undefined : JSON.stringify(body),
        credentials: 'same-origin',
      });
      if (!res.ok) throw new Error(`${path} ${res.status}`);
      return res.json() as Promise<Record<string, unknown>>;
    };
    const catalog = (await call('/catalog')) as { products: { id: string; name: string; price: number }[] };
    const milk = catalog.products.find((p) => p.name === 'حليب لتر')!;
    const tuna = catalog.products.find((p) => p.name === 'تونة')!;
    const supplier = await call('/suppliers', { name: 'مؤسسة الألبان', phone: '0551234567' });
    const order = await call('/purchases', { supplier_id: supplier.id, lines: [{ product_id: milk.id, qty_milli: 20000, unit_cost: 550 }] });
    await call(`/purchases/${String(order.id)}/receive`, { lines: [{ product_id: milk.id, qty_milli: 20000 }] });
    await call('/stock/moves', { product_id: tuna.id, kind: 'receive', qty_milli: 3000 });
    await call('/shifts/open', { opening_float: 0 });
    await call('/sales', {
      idempotency_key: crypto.randomUUID(),
      order_type: 'takeaway',
      items: [{ product_id: milk.id, qty_milli: 14000 }],
      payments: [{ method: 'cash', amount: milk.price * 14 }],
    });
    return true;
  });
  expect(ok).toBe(true);
}

test('reorder: suggestion per supplier with a WhatsApp link @api', async ({ page }) => {
  test.slow(); // sign-up and the prepared history
  await signupOwner(page, 'بقالة إعادة الطلب', 'grocery');
  await prepare(page);
  await openNav(page, 'المخزون');
  await page.getByRole('link', { name: 'اقتراح إعادة الطلب' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'اقتراح إعادة الطلب' })).toBeVisible();
  await page.getByRole('combobox', { name: 'يكفي لمدة', exact: true }).selectOption('14');

  const dairy = page.getByRole('region', { name: 'مؤسسة الألبان' });
  await expect(dairy).toContainText('حليب لتر');
  await expect(dairy).toContainText('المقترح: 8');
  const link = dairy.getByRole('link', { name: 'أرسل الطلب للمورّد عبر واتساب' });
  await expect(link).toHaveAttribute('href', /^https:\/\/wa\.me\/966551234567\?text=/);
  await expect(link).toHaveAttribute('target', '_blank');

  const loose = page.getByRole('region', { name: 'بلا مورّد' });
  await expect(loose).toContainText('تونة');
  await expect(loose).toContainText('المقترح: 2');
  await expectNothingClipped(page, 'اقتراح إعادة الطلب');
});
