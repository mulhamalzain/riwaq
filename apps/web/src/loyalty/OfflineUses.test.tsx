import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { formatDateTime } from '../renderer/format';
import { OfflineUsesList } from './OfflineUses';

// M12.9: the owner sees every promotion applied to a sale made without the internet: which one,
// how much, when it was sold, when it reached the server, and by whom.
describe('promotions on offline sales (M12.9)', () => {
  it('lists each use with the sale time, the sync time and the cashier', () => {
    const sold = '2026-12-15T13:05:00+00:00';
    const synced = '2026-12-15T15:40:00+00:00';
    render(<OfflineUsesList items={[
      { promotion: 'ساعة القهوة', discount: 640, sold_at: sold, synced_at: synced, cashier: 'سارة' },
    ]} />);
    const list = screen.getByRole('list', { name: 'عروض على مبيعات بلا اتصال' });
    const row = within(list).getByRole('listitem');
    expect(row).toHaveTextContent('ساعة القهوة');
    expect(row).toHaveTextContent('6.40');
    expect(row).toHaveTextContent(`بيعت ${formatDateTime(sold)}`);
    expect(row).toHaveTextContent(`وصلت ${formatDateTime(synced)}`);
    expect(row).toHaveTextContent('الكاشير: سارة');
  });

  it('says plainly when there are none', () => {
    render(<OfflineUsesList items={[]} />);
    expect(screen.getByText('لم يُطبَّق أي عرض على مبيعات بلا اتصال.')).toBeInTheDocument();
  });
});
