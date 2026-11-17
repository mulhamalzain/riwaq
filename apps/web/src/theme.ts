export type ThemeChoice = 'light' | 'dark' | 'auto';

const KEY = 'riwaq.theme';

/** Reads the saved theme; storage can be unavailable (private mode), so default to auto. */
export function loadTheme(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY);
    return v === 'light' || v === 'dark' ? v : 'auto';
  } catch {
    return 'auto';
  }
}

export function applyTheme(choice: ThemeChoice): void {
  const root = document.documentElement;
  if (choice === 'auto') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', choice);
  try {
    localStorage.setItem(KEY, choice);
  } catch {
    // Non-essential preference; ignore storage failures.
  }
}
