import type { Entity, Field, FieldType, View } from '@riwaq/config-schema';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render as mount, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactElement } from 'react';
import { describe, expect, it, vi } from 'vitest';
import '../i18n';
import { CalendarView, CardGrid, EntityForm, EntityList, KanbanBoard, MetricsBoard, computeMetric, type Row } from './views';

// PRD 9.6: every field type x every view type.
const TYPES: FieldType[] = [
  'short_text', 'long_text', 'number', 'money', 'percent', 'date', 'time', 'datetime', 'select',
  'multiselect', 'boolean', 'image', 'file', 'phone', 'email', 'location', 'relation', 'signature',
  'rating', 'color', 'plate_sa', 'measurements',
];

const LABELS: Record<FieldType, string> = {
  short_text: 'الاسم', long_text: 'الوصف', number: 'العدد', money: 'المبلغ', percent: 'النسبة',
  date: 'التاريخ', time: 'الوقت', datetime: 'الموعد', select: 'المرحلة', multiselect: 'الخدمات',
  boolean: 'مدفوع', image: 'الصورة', file: 'الملف', phone: 'الجوال', email: 'البريد',
  location: 'الموقع', relation: 'العميل', signature: 'التوقيع', rating: 'التقييم', color: 'اللون',
  plate_sa: 'اللوحة', measurements: 'المقاسات',
};

const fields: Field[] = TYPES.map((type) => {
  const f: Field = { key: type, label: LABELS[type], type };
  if (type === 'select') f.options = [{ value: 'waiting', label: 'في الانتظار' }, { value: 'done', label: 'جاهزة' }];
  if (type === 'multiselect') f.options = [{ value: 'wash', label: 'غسيل' }, { value: 'wax', label: 'تلميع' }];
  if (type === 'measurements') f.measurement_parts = [{ value: 'length', label: 'الطول' }, { value: 'chest', label: 'الصدر' }];
  if (type === 'relation') f.relation_entity = 'customer';
  return f;
});

const entity: Entity = { key: 'job', label: 'مهمة', storage: 'records', title_field: 'short_text', fields };

const rows: Row[] = [
  {
    id: 'r1',
    data: {
      short_text: 'كامري بيضاء', long_text: 'غسيل كامل', number: 3, money: 4500, percent: 15,
      date: '2026-11-17', time: '09:30', datetime: '2026-11-17T18:14:00Z', select: 'waiting',
      multiselect: ['wash', 'wax'], boolean: true, image: 'https://img.local/a.webp', file: 'https://f.local/a.pdf',
      phone: '0551234567', email: 'a@example.com', location: 'حي النرجس', relation: 'c1',
      signature: 'data:image/png;base64,AA', rating: 4, color: '#0F5A50', plate_sa: 'أ ب ج 1234',
      measurements: { length: 140, chest: 52 },
    },
  },
  { id: 'r2', data: { short_text: 'سوناتا', money: 5500, select: 'done', datetime: '2026-11-20T08:00:00Z' } },
];

/** Image fields load their picture through the query client (UX-1.8). */
const render = (ui: ReactElement) => mount(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

const view = (type: View['type'], extra: Partial<View> = {}): View => ({ key: type, label: `عرض ${type}`, type, entity: 'job', ...extra });

describe('renderer matrix: 22 field types x 6 views', () => {
  it('list shows a header and a value for every field type', () => {
    render(<EntityList entity={entity} view={view('list', { columns: TYPES })} rows={rows} />);
    const table = screen.getByRole('table');
    for (const type of TYPES) expect(within(table).getByRole('columnheader', { name: LABELS[type] })).toBeInTheDocument();
    expect(within(table).getByText('45.00')).toBeInTheDocument();
    expect(within(table).getByText('17/11/2026')).toBeInTheDocument();
    expect(within(table).getByText('9:30 ص')).toBeInTheDocument();
    expect(within(table).getByText('في الانتظار')).toBeInTheDocument();
    expect(within(table).getByText('غسيل، تلميع')).toBeInTheDocument();
    expect(within(table).getByText('نعم')).toBeInTheDocument();
    expect(within(table).getByText('4 من 5')).toBeInTheDocument();
    expect(within(table).getByText('الطول:', { exact: false })).toBeInTheDocument();
  });

  it('form renders an input for every field type, labeled in Arabic', () => {
    render(<EntityForm entity={entity} view={view('form')} onSubmit={() => undefined} relationOptions={{ relation: [{ value: 'c1', label: 'سارة' }] }} />);
    for (const type of TYPES) {
      const label = LABELS[type];
      const found = screen.queryAllByLabelText(new RegExp(label)).length + screen.queryAllByRole('group', { name: label }).length
        + screen.queryAllByRole('radiogroup', { name: label }).length + screen.queryAllByRole('img', { name: label }).length;
      expect(found, `input for ${type}`).toBeGreaterThan(0);
    }
  });

  it('form submits typed values: money in riyals becomes integer halalas', async () => {
    const onSubmit = vi.fn();
    render(<EntityForm entity={entity} view={view('form')} onSubmit={onSubmit} />);
    await userEvent.type(screen.getByLabelText('الاسم'), 'هايلكس');
    await userEvent.type(screen.getByLabelText('المبلغ'), '12.50');
    await userEvent.click(screen.getByRole('radio', { name: 'تقييم 5 من 5' }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'تلميع' }));
    await userEvent.click(screen.getByRole('button', { name: 'حفظ' }));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ short_text: 'هايلكس', money: 1250, rating: 5, multiselect: ['wax'] }));
  });

  it('kanban groups by stage and moves with keyboard-accessible buttons', async () => {
    const onMove = vi.fn();
    render(<KanbanBoard entity={entity} view={view('kanban', { stage_field: 'select' })} rows={rows} onMove={onMove} />);
    const waiting = screen.getByRole('region', { name: 'في الانتظار' });
    expect(within(waiting).getByText('كامري بيضاء')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'جاهزة' })).getByText('سوناتا')).toBeInTheDocument();
    await userEvent.click(within(waiting).getByRole('button', { name: 'نقل إلى «جاهزة»' }));
    expect(onMove).toHaveBeenCalledWith(rows[0], 'done');
  });

  it('calendar places items on their Riyadh day', () => {
    render(<CalendarView entity={entity} view={view('calendar', { date_field: 'datetime' })} rows={rows} initialMonth="2026-11" />);
    const cells = screen.getAllByRole('gridcell');
    const day17 = cells.find((c) => c.textContent?.startsWith('17'));
    expect(day17?.textContent).toContain('كامري بيضاء');
    const day20 = cells.find((c) => c.textContent?.startsWith('20'));
    expect(day20?.textContent).toContain('سوناتا');
  });

  it('cards show every chosen field', () => {
    render(<CardGrid entity={entity} view={view('cards', { columns: TYPES })} rows={rows.slice(0, 1)} />);
    for (const type of TYPES) expect(screen.getAllByText(LABELS[type]).length).toBeGreaterThan(0);
  });

  it('metrics compute count, sum and avg; money stays in halalas', () => {
    const metrics: View['metrics'] = [
      { key: 'c', label: 'عدد المهام', aggregate: 'count' },
      { key: 's', label: 'إجمالي المبالغ', aggregate: 'sum', field: 'money' },
      { key: 'a', label: 'متوسط المبلغ', aggregate: 'avg', field: 'money' },
    ];
    render(<MetricsBoard entity={entity} view={view('metrics', { metrics })} rows={rows} />);
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('100.00')).toBeInTheDocument();
    expect(screen.getByText('50.00')).toBeInTheDocument();
    expect(computeMetric(entity, { key: 'x', label: 'م', aggregate: 'avg', field: 'money' }, [
      { id: 'a', data: { money: 1 } }, { id: 'b', data: { money: 2 } },
    ])).toBe(2);
  });
});
