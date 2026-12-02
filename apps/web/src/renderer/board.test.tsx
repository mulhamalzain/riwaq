import type { Entity, View } from '@riwaq/config-schema';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import '../i18n';
import { KanbanBoard, type Row } from './views';

// M9.2 (PRD 18.2 path 2): a car on the board can be paid for, shows «مدفوعة» once paid, and the
// waiting-area screen (no onMove) shows the cars without any button.
const entity: Entity = {
  key: 'car_visit', label: 'سيارة', label_plural: 'طابور السيارات', storage: 'records', title_field: 'plate',
  fields: [
    { key: 'plate', label: 'رقم اللوحة', type: 'plate_sa', required: true },
    { key: 'stage', label: 'المرحلة', type: 'select', options: [
      { value: 'waiting', label: 'في الانتظار' }, { value: 'ready', label: 'جاهزة' },
    ] },
  ],
};
const board: View = { key: 'car_board', label: 'طابور السيارات', type: 'kanban', entity: 'car_visit', stage_field: 'stage', payable: true };
const rows: Row[] = [
  { id: 'a', data: { plate: 'أ ب ج 1234', stage: 'ready' }, paid: false },
  { id: 'b', data: { plate: 'د هـ و 5678', stage: 'ready' }, paid: true },
];
const draw = (onMove?: () => void, view: View = board) =>
  render(<MemoryRouter><KanbanBoard entity={entity} view={view} rows={rows} onMove={onMove} /></MemoryRouter>);

describe('stage board actions (M9.2)', () => {
  it('offers «دفع» for an unpaid item and «مدفوعة» for a paid one', () => {
    draw(vi.fn());
    const ready = screen.getByRole('region', { name: 'جاهزة' });
    const cards = within(ready).getAllByRole('listitem');
    expect(within(cards[0]!).getByRole('link', { name: 'دفع' })).toHaveAttribute('href', '/pos');
    expect(within(cards[1]!).getByText('مدفوعة')).toBeInTheDocument();
    expect(within(cards[1]!).queryByRole('link', { name: 'دفع' })).toBeNull();
  });

  it('shows no payment for a board that is not payable', () => {
    draw(vi.fn(), { ...board, payable: false });
    expect(screen.queryByRole('link', { name: 'دفع' })).toBeNull();
    expect(screen.queryByText('مدفوعة')).toBeNull();
  });

  it('the waiting-area screen has no buttons and no payment link', () => {
    draw(undefined);
    expect(screen.getByText('أ ب ج 1234')).toBeInTheDocument();
    expect(screen.queryAllByRole('button')).toHaveLength(0);
    expect(screen.queryByRole('link', { name: 'دفع' })).toBeNull();
  });
});
