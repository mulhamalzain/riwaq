import { expect, test } from '@playwright/test';
import { chooseBusinessType, loginWithOtp, openNav, randomPhone, showAllLinks } from './auth-helpers';
import { expectNothingClipped } from './clip';

// UX-1.6 (owner rule): no text is ever cut off, on any page and device; no page slides sideways;
// no page logs an error.
test.use({ serviceWorkers: 'block' });

const LONG = 'منتج باسم طويل جدًا يتجاوز ستين حرفًا حتى نتأكد أن النص يلتف ولا يُقص أبدًا';

for (const type of ['cafe', 'tailor_men']) {
  test(`no clipped text anywhere (${type}) @api`, async ({ page }) => {
    test.slow(); // visits every screen
    test.setTimeout(240_000); // ~25 screens, measured 60-110 s on the slowest device
    const errors: string[] = [];
    // Expected answers while signed out or without a logo are not page errors.
    page.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(e.message));

    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expectNothingClipped(page, '/');
    for (const pubPath of ['/for/restaurant', '/pricing', '/privacy', '/terms', '/contact', '/tools', '/help', '/status']) {
      await page.goto(pubPath);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expectNothingClipped(page, pubPath);
    }
    await loginWithOtp(page, randomPhone());
    await expect(page.getByRole('heading', { name: 'جهّز نشاطك' })).toBeVisible();
    await expectNothingClipped(page, 'onboarding');
    await page.getByLabel('اسم النشاط').fill('محل الاسم الطويل للاختبار على كل المقاسات');
    await chooseBusinessType(page, type);
    await page.getByRole('button', { name: 'ابدأ' }).click();
    await expect(page.getByRole('heading', { name: /^أهلًا بك في/ })).toBeVisible();
    await expectNothingClipped(page, 'home');
    await showAllLinks(page);
    await expectNothingClipped(page, 'menu opened');

    await page.goto('/app/products/new');
    const name = page.getByLabel(/^اسم (المنتج|الخدمة)/);
    await name.fill(LONG);
    await page.getByLabel('السعر').fill('12345.50');
    await page.getByText('خيارات إضافية').click();
    await expectNothingClipped(page, 'product form');
    await page.getByRole('button', { name: 'حفظ' }).click();
    await expect(page.getByRole('link', { name: LONG })).toBeVisible();
    await expectNothingClipped(page, 'products');
    for (const path of ['/app/customers', '/app/customers/new', '/app/invoices', '/stock', '/recipes', '/purchases', '/transfers', '/branches', '/stock/reorder', '/products/tools', '/loyalty', '/orders', '/storefront', '/subscription', '/settings/devices', '/gift-cards', '/expenses', '/reports', '/quotes']) {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
      await expectNothingClipped(page, path);
    }

    await openNav(page, 'الكاشير');
    await page.getByLabel('المبلغ الافتتاحي').fill('100');
    await expectNothingClipped(page, 'open shift');
    await page.getByRole('button', { name: 'فتح الصندوق' }).click();
    await page.getByRole('button', { name: new RegExp(`^${LONG}`) }).click();
    await expectNothingClipped(page, 'cashier');
    await page.getByRole('button', { name: 'دفع', exact: true }).click();
    await expectNothingClipped(page, 'payment');
    await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
    await expect(page.locator('article.receipt')).toBeVisible();
    await expectNothingClipped(page, 'receipt');
    await page.goto('/home');
    await expect(page.getByRole('region', { name: 'مؤشرات اليوم' })).toBeVisible();
    await expectNothingClipped(page, 'home with sales');

    for (const tab of ['fields', 'cashier', 'menu', 'logo', 'home', 'advanced']) {
      await page.goto(`/designer?tab=${tab}`);
      await expect(page.getByRole('tabpanel')).toBeVisible();
      await expectNothingClipped(page, `designer ${tab}`);
    }
    await page.goto('/designer?tab=fields');
    for (const kind of ['منتج', 'خدمة', 'عميل', 'فاتورة', 'طلب خارجي']) {
      const button = page.getByRole('region', { name: 'العناصر' }).getByRole('button', { name: kind, exact: true });
      if ((await button.count()) === 0) continue;
      await button.click();
      await expectNothingClipped(page, `designer fields of ${kind}`);
    }
    await page.getByRole('main').getByText('المزيد', { exact: true }).last().click(); // the designer's, not the phone menu's
    await page.getByText('شاشات أخرى').click();
    await page.getByRole('button', { name: /^خيارات/ }).first().click();
    await expect(page.getByRole('menu')).toBeVisible();
    await expectNothingClipped(page, 'designer with everything open');
    await page.keyboard.press('Escape');

    await page.getByRole('button', { name: 'اسأل رِواق' }).click();
    await expect(page.getByRole('dialog', { name: 'مساعد رِواق' }).getByRole('listitem').first()).toBeVisible();
    await expectNothingClipped(page, 'assistant');

    if (type === 'cafe') {
      for (const v of ['external_orders', 'external_board', 'external_calendar', 'external_form']) {
        await page.goto(`/app/${v}`);
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
        await expectNothingClipped(page, v);
      }
    }
    expect(errors).toEqual([]);
  });
}
