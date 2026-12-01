import type { Me } from './session';

/**
 * Who was signed in on this device, so the cashier still opens after a reload with no internet
 * (M6.7). It holds no token, phone or email and grants nothing on the server: it only lets the
 * app show this device's saved catalog and queue sales. Kept 7 days, the same window in which
 * the server accepts an offline sale.
 */
const KEY = 'riwaq.session';
const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

export function saveMe(me: Me): void {
  try {
    const user = { ...me.user, phone: null, email: null };
    localStorage.setItem(KEY, JSON.stringify({ at: Date.now(), me: { ...me, user } }));
  } catch {
    // Storage unavailable (private mode): the app just asks to sign in after an offline reload.
  }
}

export function loadSavedMe(): Me | null {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? 'null') as { at: number; me: Me } | null;
    return saved && Date.now() - saved.at < MAX_AGE_MS ? saved.me : null;
  } catch {
    return null;
  }
}

export function forgetMe(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {
    // Nothing was saved.
  }
}
