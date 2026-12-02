import type { Entity, View } from '@riwaq/config-schema';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { CalendarView, type Row } from './views';

// M9.4 (PRD 18.2 path 3): a barber's calendar shows each booking with its time and chair,
// in time order, so the owner sees who sits where without opening each booking.
const entity: Entity = {
  key: 'chair_booking', label: 'حجز', label_plural: 'حجوزات الكراسي', storage: 'records', title_field: 'customer_name',
  schedule: { provider_field: 'chair', start_field: 'starts_at', duration_field: 'duration' },
  fields: [
    { key: 'customer_name', label: 'اسم العميل', type: 'short_text', required: true },
    { key: 'chair', label: 'الكرسي', type: 'select', options: [
      { value: 'chair_1', label: 'الكرسي 1' }, { value: 'chair_2', label: 'الكرسي 2' },
    ] },
    { key: 'starts_at', label: 'الموعد', type: 'datetime', required: true },
    { key: 'duration', label: 'المدة بالدقائق', type: 'number' },
  ],
};
const view: View = { key: 'chair_calendar', label: 'مواعيد الكراسي', type: 'calendar', entity: 'chair_booking', date_field: 'starts_at' };
const rows: Row[] = [
  { id: 'b', data: { customer_name: 'فهد', chair: 'chair_2', starts_at: '2026-12-20T13:30:00+03:00', duration: 45 } },
  { id: 'a', data: { customer_name: 'سالم', chair: 'chair_1', starts_at: '2026-12-20T07:00:00Z', duration: 30 } },
];

describe('appointments calendar (M9.4)', () => {
  it('shows the time and chair of each booking, earliest first', () => {
    render(<MemoryRouter><CalendarView entity={entity} view={view} rows={rows} initialMonth="2026-12" /></MemoryRouter>);
    const day = screen.getAllByRole('gridcell').find((c) => c.textContent?.startsWith('20'))!;
    const items = within(within(day).getByRole('list')).getAllByRole('listitem').map((li) => li.textContent);
    expect(items).toEqual(['10:00 ص · الكرسي 1 · سالم', '1:30 م · الكرسي 2 · فهد']);
  });

  it('phones get the month as a list by day, with a count in each day cell', () => {
    render(<MemoryRouter><CalendarView entity={entity} view={view} rows={rows} initialMonth="2026-12" /></MemoryRouter>);
    const agenda = screen.getByRole('region', { name: 'مواعيد الشهر' });
    expect(within(agenda).getByRole('heading', { name: 'الأحد 20 ديسمبر' })).toBeInTheDocument();
    expect(within(agenda).getAllByRole('listitem').map((li) => li.textContent))
      .toEqual(['10:00 ص · الكرسي 1 · سالم', '1:30 م · الكرسي 2 · فهد']);
    expect(screen.getByLabelText('موعدان')).toHaveTextContent('2');
  });

  it('keeps plain calendars as they were', () => {
    const plain: Entity = { ...entity, schedule: undefined };
    render(<MemoryRouter><CalendarView entity={plain} view={view} rows={rows} initialMonth="2026-12" /></MemoryRouter>);
    const day = screen.getAllByRole('gridcell').find((c) => c.textContent?.startsWith('20'))!;
    expect(within(day).getByText('سالم')).toBeInTheDocument();
    expect(within(day).queryByText(/الكرسي/)).toBeNull();
  });
});
