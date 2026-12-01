import 'fake-indexeddb/auto';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { db, enqueueSale, pendingCount } from './outbox';
import { ReviewDialog } from './ReviewDialog';

beforeEach(async () => {
  await db.outbox.clear();
  await enqueueSale('t1', { idempotency_key: 'bad', items: [], payments: [{ method: 'cash', amount: 1600 }] });
  await db.outbox.update('bad', { status: 'review', error: 'هذا المنتج غير متاح للبيع.' });
  await enqueueSale('t2', { idempotency_key: 'other', items: [], payments: [{ method: 'cash', amount: 900 }] });
  await db.outbox.update('other', { status: 'review', error: 'x' });
});

describe('sales that need a review (PRD 15.1, M6.7)', () => {
  it('lists when, how much and why, for this shop only, and sends again on request', async () => {
    const retry = vi.fn(async () => {});
    render(<ReviewDialog tenantId="t1" count={1} onRetry={retry} />);
    fireEvent.click(screen.getByRole('button', { name: 'عملية واحدة تحتاج مراجعة' }));
    expect(await screen.findByText('هذا المنتج غير متاح للبيع.')).toBeInTheDocument();
    expect(screen.getByText('16.00')).toBeInTheDocument();
    expect(screen.queryByText('9.00')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'أعد الإرسال' }));
    await waitFor(() => expect(retry).toHaveBeenCalledTimes(1));
    expect(await pendingCount('t1')).toBe(1);
    expect(await db.outbox.get('other')).toMatchObject({ status: 'review' });
  });
});
