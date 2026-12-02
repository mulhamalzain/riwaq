import { expect, test } from '@playwright/test';
import gallery from '../../templates/gallery.json' with { type: 'json' };
import profiles from '../../templates/profiles.json' with { type: 'json' };
import { chooseBusinessType, openNav, signupOwner } from './auth-helpers';

// UX-1.2 to 1.4 and 1.10: what a shop sees fits its business type; name and type always visible.
test.use({ serviceWorkers: 'block' });

const CASES = [
  { key: 'restaurant', type: 'مطعم', items: 'المنتجات' },
  { key: 'barber', type: 'حلاق رجالي', items: 'الخدمات' },
  { key: 'tailor_men', type: 'خياط رجالي', items: 'الخدمات' },
  { key: 'car_wash', type: 'مغسلة سيارات', items: 'الخدمات' },
  { key: 'grocery', type: 'بقالة وتموينات', items: 'المنتجات' },
] as const;
const types = profiles.types as Record<string, { screens: string[]; ask: string[]; catalog: { products: { name: string }[] } }>;

for (const c of CASES) {
  test(`${c.key}: header, starter items, gallery and examples fit the business @api`, async ({ page }) => {
    test.slow(); // sign-up + four screens
    await signupOwner(page, 'محل المطابقة', c.key);
    const shop = page.getByRole('button', { name: 'محلاتك: محل المطابقة' });
    await expect(shop).toContainText('محل المطابقة');
    await expect(shop).toContainText(c.type);

    await openNav(page, c.items);
    await expect(page.getByRole('heading', { level: 1, name: c.items })).toBeVisible();
    await expect(page.getByRole('link', { name: types[c.key]!.catalog.products[0]!.name, exact: true })).toBeVisible();

    await page.getByRole('button', { name: 'اسأل رِواق' }).click();
    const assistant = page.getByRole('dialog', { name: 'مساعد رِواق' });
    const mine = types[c.key]!.ask;
    await expect(assistant.getByRole('listitem')).toHaveText(mine);
    await expect(assistant.getByLabel('اكتب طلبك')).toHaveAttribute('placeholder', `مثال: ${mine[0]}`);
    for (const other of CASES.filter((o) => o.key !== c.key)) {
      for (const text of types[other.key]!.ask.filter((a) => !mine.includes(a))) await expect(assistant.getByText(text, { exact: true })).toHaveCount(0);
    }
    await page.getByRole('button', { name: 'إغلاق المساعد' }).click();

    await openNav(page, 'المصمّم');
    const region = page.getByRole('region', { name: 'معرض الشاشات الجاهزة' });
    await expect(region).toBeVisible();
    // The public menu is built in M13: until then the designer does not offer it (owner, 2026-12-01).
    await expect(page.getByRole('tab')).toHaveText(['الشاشات والحقول', 'الكاشير والإيصال', 'الشعار', 'الرئيسية', 'متقدم']);
    for (const g of gallery.items) {
      const add = region.getByRole('button', { name: `أضف شاشة ${g.title}` });
      // A new shop already has the screens of its business (M9.1): shown as «مضافة», not offered
      // again (UX-1.13). Everything else is folded under «شاشات أخرى».
      if (types[c.key]!.screens.includes(g.id)) {
        await expect(add).toHaveCount(0);
        await expect(region.getByRole('listitem').filter({ hasText: g.title }).getByText('مضافة', { exact: true })).toBeVisible();
      } else await expect(add).toBeHidden();
    }
    await region.getByText('شاشات أخرى').click();
    await expect(region.getByRole('button')).toHaveCount(gallery.items.length - types[c.key]!.screens.length);
  });
}

test('one person, two shops: the header switches between them @api', async ({ page }) => {
  test.slow();
  await signupOwner(page, 'حلاق الأول', 'barber');
  await page.getByRole('button', { name: /^محلاتك/ }).click();
  await page.getByRole('menuitem', { name: 'إضافة محل جديد' }).click();
  await page.getByLabel('اسم النشاط').fill('بقالة الثاني');
  await chooseBusinessType(page, 'grocery');
  await page.getByRole('button', { name: 'ابدأ' }).click();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في بقالة الثاني' })).toBeVisible();
  await page.getByRole('button', { name: 'محلاتك: بقالة الثاني' }).click();
  await page.getByRole('menuitem', { name: /حلاق الأول/ }).click();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في حلاق الأول' })).toBeVisible();
  await openNav(page, 'الخدمات');
  await expect(page.getByRole('link', { name: 'قص شعر', exact: true })).toBeVisible();
});

test('choosing the business: search finds it without exact spelling @api', async ({ page }) => {
  await signupOwner(page, 'محل البحث', 'other');
  await page.getByRole('button', { name: /^محلاتك/ }).click();
  await page.getByRole('menuitem', { name: 'إضافة محل جديد' }).click();
  await page.getByLabel('ابحث عن نشاطك').fill('مغسله');
  await expect(page.getByRole('radio')).toHaveCount(2);
  await page.getByLabel('ابحث عن نشاطك').fill('زززز');
  await expect(page.getByRole('status').filter({ hasText: 'نشاط آخر' })).toBeVisible();
});

test('the cashier buttons stay free while the assistant is open or closed @api', async ({ page }) => {
  test.slow();
  await signupOwner(page, 'مقهى الأزرار', 'cafe');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  const pay = page.getByRole('button', { name: 'دفع', exact: true });
  const free = () =>
    pay.evaluate((el) => {
      const b = el.getBoundingClientRect();
      const points = [0.1, 0.5, 0.9].map((f) => document.elementFromPoint(b.left + b.width * f, b.top + b.height / 2));
      return points.every((p) => p !== null && (el.contains(p) || p.contains(el)));
    });
  await pay.scrollIntoViewIfNeeded();
  expect(await free()).toBe(true);
  if ((page.viewportSize()?.width ?? 0) >= 768) {
    await page.getByRole('button', { name: 'اسأل رِواق' }).click();
    await expect(page.getByRole('dialog', { name: 'مساعد رِواق' })).toBeVisible();
    await pay.scrollIntoViewIfNeeded();
    expect(await free()).toBe(true);
    await pay.click();
    await expect(page.getByRole('button', { name: 'تأكيد الدفع' })).toBeVisible();
  }
});
