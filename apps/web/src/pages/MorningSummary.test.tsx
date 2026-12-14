import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { MorningSummaryCard } from './MorningSummary';

// M12.6: «ملخص الصباح» on the home screen: the server's lines, in the server's order, as a list.
describe('morning summary card (M12.6)', () => {
  it('shows the title and every line the server wrote, in order', () => {
    render(<MorningSummaryCard summary={{
      title: 'ملخص الصباح',
      day: '2026-12-16',
      source: 'ai',
      lines: ['قاربت على النفاد: حليب لتر.', 'مبيعات أمس: 32.00 ر.س من 1 عملية.'],
    }} />);
    const card = screen.getByRole('region', { name: 'ملخص الصباح' });
    const items = within(card).getAllByRole('listitem').map((li) => li.textContent);
    expect(items).toEqual(['قاربت على النفاد: حليب لتر.', 'مبيعات أمس: 32.00 ر.س من 1 عملية.']);
  });
});
