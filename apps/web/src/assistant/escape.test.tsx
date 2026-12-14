import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { AssistantLauncher } from './AssistantPanel';
import { useAssistant } from './store';

// Owner batch 2026-12-15: Escape closes the assistant on phones too, and focus goes back to the
// button that opened it. After «تطبيق» the preview card (and the focused button) disappears,
// so focus falls to the page: Escape must still close the panel from there.
describe('assistant panel and Escape', () => {
  beforeEach(() => {
    useAssistant.setState({ open: false });
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('offline in unit tests'))));
  });

  function openPanel() {
    render(
      <MemoryRouter>
        <AssistantLauncher />
      </MemoryRouter>,
    );
    const launcher = screen.getByRole('button', { name: 'اسأل رِواق' });
    fireEvent.click(launcher);
    expect(screen.getByRole('dialog', { name: 'مساعد رِواق' })).toBeTruthy();
    return launcher;
  }

  it('closes from inside the panel and focuses the launcher', () => {
    const launcher = openPanel();
    fireEvent.keyDown(screen.getByLabelText('اكتب طلبك'), { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'مساعد رِواق' })).toBeNull();
    expect(document.activeElement).toBe(launcher);
  });

  it('closes when focus has fallen to the page (after «تطبيق»)', () => {
    const launcher = openPanel();
    act(() => (document.activeElement as HTMLElement).blur());
    expect(document.activeElement).toBe(document.body);
    fireEvent.keyDown(document.body, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'مساعد رِواق' })).toBeNull();
    expect(document.activeElement).toBe(launcher);
  });
});
