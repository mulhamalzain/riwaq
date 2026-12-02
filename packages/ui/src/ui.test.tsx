import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import {
  Button,
  Chip,
  Dialog,
  EmptyState,
  IconButton,
  Money,
  Skeleton,
  TextField,
  formatMoney,
} from './index';

describe('Button', () => {
  it('fires onClick', async () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>حفظ</Button>);
    await userEvent.click(screen.getByRole('button', { name: 'حفظ' }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  it('is busy and not clickable while loading', async () => {
    const onClick = vi.fn();
    render(
      <Button loading onClick={onClick}>
        دفع
      </Button>,
    );
    const btn = screen.getByRole('button', { name: 'دفع' });
    expect(btn).toHaveAttribute('aria-busy', 'true');
    expect(btn).toBeDisabled();
    await userEvent.click(btn);
    expect(onClick).not.toHaveBeenCalled();
  });

  it('uses the 56px cashier size', () => {
    render(<Button size="pos">دفع</Button>);
    expect(screen.getByRole('button')).toHaveClass('min-h-14');
  });
});

describe('IconButton', () => {
  it('requires an accessible Arabic name', () => {
    render(<IconButton label="إغلاق" icon={<span aria-hidden />} />);
    expect(screen.getByRole('button', { name: 'إغلاق' })).toBeInTheDocument();
  });
});

describe('TextField', () => {
  it('links label, hint and error, and marks invalid', () => {
    render(
      <TextField label="رقم الجوال" hint="مثال: 05xxxxxxxx" error="هذا الحقل مطلوب." required />,
    );
    const input = screen.getByLabelText(/رقم الجوال/);
    expect(input).toBeRequired();
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription(/هذا الحقل مطلوب\./);
    expect(screen.getByRole('alert')).toHaveTextContent('هذا الحقل مطلوب.');
  });

  it('is valid when there is no error', () => {
    render(<TextField label="الاسم" />);
    expect(screen.getByLabelText('الاسم')).toHaveAttribute('aria-invalid', 'false');
  });
});

describe('Money', () => {
  it('formats halalas with western digits and two decimals', () => {
    expect(formatMoney(125000)).toBe('1,250.00');
    expect(formatMoney(5)).toBe('0.05');
    expect(formatMoney(-1999)).toBe('-19.99');
  });

  it('rejects non-integer amounts (money is never a float)', () => {
    expect(() => formatMoney(10.5)).toThrow();
  });

  it('renders the amount before the currency mark, with tabular digits', () => {
    render(<Money halalas={4500} />);
    const el = screen.getByText('45.00').parentElement!;
    expect(el).toHaveClass('tabular');
    expect(el.textContent).toBe('45.00 ر.س');
    expect(el).toHaveAccessibleName('45.00 ريال سعودي');
  });

  it('isolates the number left-to-right so a negative sign stays in front', () => {
    render(<Money halalas={-1999} />);
    expect(screen.getByText('-19.99')).toHaveAttribute('dir', 'ltr');
  });
});

describe('Chip', () => {
  it('shows status as text, not color alone', () => {
    render(<Chip tone="success">متاحة</Chip>);
    expect(screen.getByText('متاحة')).toBeInTheDocument();
  });
});

describe('EmptyState', () => {
  it('has one line of text and one action', async () => {
    const onAction = vi.fn();
    render(
      <EmptyState
        text="لا توجد منتجات بعد. أضف أول منتج لتبدأ البيع."
        actionLabel="إضافة منتج"
        onAction={onAction}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'إضافة منتج' }));
    expect(onAction).toHaveBeenCalledOnce();
  });
});

describe('Skeleton', () => {
  it('is hidden from assistive tech', () => {
    const { container } = render(<Skeleton className="h-4" />);
    expect(container.firstChild).toHaveAttribute('aria-hidden', 'true');
  });
});

describe('Dialog', () => {
  it('opens with a title, confirms, and closes on cancel', async () => {
    const onConfirm = vi.fn();
    render(
      <Dialog
        trigger={<Button>حذف</Button>}
        title="حذف المنتج"
        description="هل تريد حذف المنتج؟ يمكنك استعادته خلال 30 يومًا."
        confirmLabel="حذف"
        cancelLabel="إلغاء"
        tone="danger"
        onConfirm={onConfirm}
      />,
    );
    await userEvent.click(screen.getByRole('button', { name: 'حذف' }));
    const dialog = screen.getByRole('dialog', { name: 'حذف المنتج' });
    expect(dialog).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'إلغاء' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it('can be opened by the page and stays open when confirm returns false', async () => {
    const results = [false, undefined];
    function Page() {
      const [open, setOpen] = useState(true);
      return (
        <Dialog open={open} onOpenChange={setOpen} title="الوزن" confirmLabel="إضافة" cancelLabel="إلغاء"
          onConfirm={() => results.shift()} />
      );
    }
    render(<Page />);
    expect(screen.getByRole('dialog', { name: 'الوزن' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'إضافة' }));
    expect(screen.getByRole('dialog', { name: 'الوزن' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'إضافة' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
