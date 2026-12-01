import { expect, test } from '@playwright/test';
import gallery from '../../templates/gallery.json' with { type: 'json' };
import profiles from '../../templates/profiles.json' with { type: 'json' };
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M9.1 (PRD 11): a new shop starts with the screens of its business, ready to use.
test.use({ serviceWorkers: 'block' });

test('tailor: an order from measuring to the next stage @api', async ({ page }) => {
  test.slow(); // sign-up + three screens
  await signupOwner(page, 'خياط القالب', 'tailor_men');
  await openNav(page, 'مقاسات العملاء');
  await expect(page.getByRole('heading', { level: 1, name: 'مقاسات العملاء' })).toBeVisible();
  await openNav(page, 'طلبات التفصيل');
  await page.getByRole('link', { name: 'طلب تفصيل جديد' }).click();
  await page.getByLabel('اسم العميل').fill('خالد');
  const due = page.getByRole('group', { name: 'تاريخ التسليم' });
  await due.getByLabel('اليوم').selectOption('20');
  await due.getByLabel('الشهر').selectOption('يناير');
  await due.getByLabel('السنة').fill('2030');
  await page.getByLabel('المبلغ').fill('300');
  await page.getByLabel('العربون').fill('100');
  await page.getByRole('button', { name: 'حفظ' }).click();
  const cut = page.getByRole('region', { name: 'قص', exact: true });
  await expect(cut.getByText('خالد')).toBeVisible();
  await cut.getByRole('button', { name: 'نقل إلى «خياطة»' }).click();
  await expect(page.getByRole('region', { name: 'خياطة', exact: true }).getByText('خالد')).toBeVisible();
});

const items = gallery.items as { id: string; views: { key: string; label: string; type: string }[] }[];
const types = profiles.types as Record<string, { screens: string[] }>;
// One business per ready-made screen: it opens, its form opens, and nothing is cut off.
for (const key of ['restaurant', 'grocery', 'barber', 'car_wash', 'laundry', 'car_workshop', 'phone_repair', 'clinic_reception', 'training_center', 'gym', 'equipment_rental']) {
  test(`${key}: its screens are in the menu and work @api`, async ({ page }) => {
    test.slow(); // sign-up + every screen of the business
    await signupOwner(page, 'محل القالب', key);
    for (const id of types[key]!.screens) {
      for (const view of items.find((i) => i.id === id)!.views) {
        if (view.type === 'form') {
          await page.getByRole('main').getByRole('link', { name: view.label }).click();
          await expect(page.getByRole('button', { name: 'حفظ' })).toBeVisible();
        } else {
          await openNav(page, view.label);
          await expect(page.getByRole('heading', { level: 1, name: view.label })).toBeVisible();
        }
        await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
        await expectNothingClipped(page, view.key);
      }
    }
  });
}
