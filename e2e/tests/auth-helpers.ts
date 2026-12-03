import { expect, type Page } from '@playwright/test';
import businessTypes from '../../templates/business_types.json' with { type: 'json' };
import { settle } from './helpers';

// Local Compose stack only: OTP codes come from the API's dev SMS inbox.
const API = process.env.E2E_API_URL ?? 'http://127.0.0.1:8000';

export function randomPhone(): string {
  return `05${Math.floor(10_000_000 + Math.random() * 89_999_999)}`;
}

/** Reads the OTP from the API's development-only SMS inbox (404 in any other env). */
export async function readOtp(phone: string): Promise<string> {
  const res = await fetch(`${API}/api/v1/dev/sms/${phone}`);
  if (!res.ok) return '';
  const body = (await res.json()) as { message: string };
  return body.message.match(/\d{6}/)?.[0] ?? '';
}

/** The latest message sent to a phone (development inbox). */
export async function readSms(phone: string): Promise<string> {
  const res = await fetch(`${API}/api/v1/dev/sms/${phone}`);
  return res.ok ? ((await res.json()) as { message: string }).message : '';
}

export async function loginWithOtp(page: Page, phone: string): Promise<void> {
  await page.goto('/login');
  await settle(page);
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByRole('button', { name: 'أرسل الرمز' }).click();
  await expect(page.getByRole('heading', { name: 'أدخل رمز التحقق' })).toBeVisible();
  await expect.poll(() => readOtp(phone), { timeout: 10_000 }).toMatch(/^\d{6}$/);
  await page.getByLabel('رمز التحقق').fill(await readOtp(phone));
  await page.getByRole('button', { name: 'تأكيد' }).click();
}


/** Fresh owner of a new tenant of the given business type, landed on /home. */
export async function signupOwner(page: Page, shopName: string, businessType: string): Promise<void> {
  await loginWithOtp(page, randomPhone());
  await expect(page.getByRole('heading', { name: 'جهّز نشاطك' })).toBeVisible();
  await page.getByLabel('اسم النشاط').fill(shopName);
  await chooseBusinessType(page, businessType);
  await page.getByRole('button', { name: 'ابدأ' }).click();
  // M9.6: «نشاط آخر» shows the proposed system first.
  if (businessType === 'other') await page.getByRole('button', { name: 'ابدأ بهذا النظام' }).click();
  await expect(page.getByRole('heading', { name: `أهلًا بك في ${shopName}` })).toBeVisible();
}

/** Picks the type in the grouped grid of the sign-up screen. */
export async function chooseBusinessType(page: Page, key: string): Promise<void> {
  const name = businessTypes.groups.flatMap((g) => g.types).find((t) => t.key === key)!.name;
  await page.getByRole('radiogroup', { name: 'نوع النشاط' }).getByText(name, { exact: true }).click();
  await expect(page.getByRole('radio', { name, exact: true })).toBeChecked();
}

/** Opens a screen from the menu; on phones the less used screens are under «المزيد». */
export async function openNav(page: Page, name: string): Promise<void> {
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  const link = nav.getByRole('link', { name, exact: true });
  await menuLoaded(page);
  if (!(await link.isVisible())) await showAllLinks(page);
  const href = await link.getAttribute('href');
  await link.click();
  // Screens load on demand: the address changes first and the app finishes the move after the
  // screen's code arrives. Wait for the app itself (the menu marks the current page), so the next
  // «المزيد» tap is not closed by a move still in progress (the menu closes on every move, M9.4).
  if (href) await nav.locator(`a[href="${href}"][aria-current="page"]`).first().waitFor({ state: 'attached' });
}

/** Phones: opens «المزيد» so every menu link is on screen. Other devices show them all already. */
export async function showAllLinks(page: Page): Promise<void> {
  await menuLoaded(page);
  const more = page.getByRole('navigation', { name: 'القائمة الرئيسية' }).getByRole('button', { name: 'المزيد' });
  if ((await more.isVisible()) && (await more.getAttribute('aria-expanded')) === 'false') await more.click();
}

/** Opens the designer on one of its tabs. */
export async function openDesignerTab(page: Page, tab: string): Promise<void> {
  if (!/\/designer/.test(page.url())) await openNav(page, 'المصمّم');
  await page.getByRole('tab', { name: tab, exact: true }).click();
}

/** Runs a named action from an item's «⋯» menu. */
export async function menuAction(page: Page, item: string, action: string): Promise<void> {
  await page.getByRole('button', { name: `خيارات ${item}`, exact: true }).click();
  await page.getByRole('menuitem', { name: action, exact: true }).click();
}

/** The menu is drawn from the shop's config: wait for it, not only for the fixed links. */
async function menuLoaded(page: Page): Promise<void> {
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  // The products link waits for the shop's screens to load; on phones of a restaurant it can sit
  // under «المزيد» (tables and kitchen take the bottom bar, M10), so either place counts.
  await expect(nav.getByRole('link', { name: /^(المنتجات|الخدمات)$/ }).or(nav.getByRole('button', { name: 'المزيد' })).first()).toBeVisible();
}
