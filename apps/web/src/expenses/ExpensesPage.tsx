import { Button, Card, Dialog, EmptyState, Money, Skeleton, TextField } from '@riwaq/ui';
import { Receipt } from '@phosphor-icons/react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { DateInput } from '../renderer/DateInput';
import { ImageInput, MediaImage } from '../renderer/media';

type ExpenseCategory = 'rent' | 'salaries' | 'utilities' | 'materials' | 'maintenance' | 'marketing' | 'other';

interface ExpenseItem {
  id: string;
  branch_id: string | null;
  category: ExpenseCategory;
  title: string;
  amount_halalas: number;
  vat_halalas: number;
  expense_date: string;
  recurring_monthly: boolean;
  attachment_media_id: string | null;
  notes: string;
}

interface ExpensesResponse {
  items: ExpenseItem[];
  total_halalas: number;
  total_vat_halalas: number;
}

interface Branch {
  id: string;
  name: string;
}

const CATEGORIES: ExpenseCategory[] = ['rent', 'salaries', 'utilities', 'materials', 'maintenance', 'marketing', 'other'];
const SELECT = 'min-h-11 w-full rounded-field border border-border-input bg-surface px-3 text-base text-text';

function todayIso(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh' }).format(new Date());
}

function toHalalas(sar: string): number {
  const n = Number(sar.trim());
  if (!Number.isFinite(n) || n < 0) return 0;
  return Math.round(n * 100);
}

export function ExpensesPage() {
  const { t } = useTranslation();
  const me = useSession((s) => s.me);
  const canView = me?.permissions.includes('expenses.view') ?? true;
  const canManage = me?.permissions.includes('expenses.manage') ?? true;

  const [fromDate, setFromDate] = useState<string | null>(null);
  const [toDate, setToDate] = useState<string | null>(null);
  const [branchFilter, setBranchFilter] = useState<string>('');
  const [categoryFilter, setCategoryFilter] = useState<string>('');

  const [branches, setBranches] = useState<Branch[]>([]);
  const [data, setData] = useState<ExpensesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<ExpenseItem | null>(null);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState<ExpenseCategory>('rent');
  const [branchId, setBranchId] = useState('');
  const [amountSar, setAmountSar] = useState('');
  const [vatSar, setVatSar] = useState('0');
  const [expenseDate, setExpenseDate] = useState<string | null>(todayIso());
  const [recurring, setRecurring] = useState(false);
  const [attachmentId, setAttachmentId] = useState<string | null>(null);
  const [notes, setNotes] = useState('');
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const fetchExpenses = useCallback(async (): Promise<{ exp: ExpensesResponse; br: Branch[] }> => {
    const qs = new URLSearchParams();
    if (fromDate) qs.set('from', fromDate);
    if (toDate) qs.set('to', toDate);
    if (branchFilter) qs.set('branch_id', branchFilter);
    if (categoryFilter) qs.set('category', categoryFilter);
    const q = qs.toString() ? `?${qs.toString()}` : '';
    const [exp, brRes] = await Promise.all([
      api<ExpensesResponse>(`/expenses${q}`),
      api<{ items: Branch[] }>('/branches').catch(() => ({ items: [] })),
    ]);
    return { exp, br: brRes.items ?? [] };
  }, [fromDate, toDate, branchFilter, categoryFilter]);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchExpenses();
      setData(res.exp);
      setBranches(res.br);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setLoading(false);
    }
  }, [fetchExpenses, t]);

  useEffect(() => {
    if (!canView) return;
    let active = true;
    fetchExpenses()
      .then((res) => {
        if (!active) return;
        setData(res.exp);
        setBranches(res.br);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [canView, fetchExpenses, t]);

  function openNew() {
    setEditing(null);
    setTitle('');
    setCategory('rent');
    setBranchId('');
    setAmountSar('');
    setVatSar('0');
    setExpenseDate(todayIso());
    setRecurring(false);
    setAttachmentId(null);
    setNotes('');
    setFormError(null);
    setDialogOpen(true);
  }

  function openEdit(item: ExpenseItem) {
    setEditing(item);
    setTitle(item.title);
    setCategory(item.category);
    setBranchId(item.branch_id ?? '');
    setAmountSar((item.amount_halalas / 100).toFixed(2));
    setVatSar((item.vat_halalas / 100).toFixed(2));
    setExpenseDate(item.expense_date);
    setRecurring(item.recurring_monthly);
    setAttachmentId(item.attachment_media_id);
    setNotes(item.notes);
    setFormError(null);
    setDialogOpen(true);
  }

  async function submitForm(): Promise<boolean> {
    const amountHalalas = toHalalas(amountSar);
    const vatHalalas = toHalalas(vatSar || '0');
    if (!title.trim() || amountHalalas <= 0 || !expenseDate || saving) {
      setFormError(t('errors.unexpected'));
      return false;
    }
    setSaving(true);
    setFormError(null);
    try {
      const payload = {
        branch_id: branchId || null,
        category,
        title: title.trim(),
        amount_halalas: amountHalalas,
        vat_halalas: vatHalalas,
        expense_date: expenseDate,
        recurring_monthly: recurring,
        attachment_media_id: attachmentId,
        notes: notes.trim(),
      };
      if (editing) {
        await api(`/expenses/${editing.id}`, { method: 'PATCH', body: payload });
      } else {
        await api('/expenses', { method: 'POST', body: payload });
      }
      setDialogOpen(false);
      setStatus(t('expenses.saved'));
      await load();
      return true;
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function remove(id: string) {
    if (!window.confirm(t('expenses.confirmDelete'))) return;
    try {
      await api(`/expenses/${id}`, { method: 'DELETE' });
      setStatus(t('expenses.deleted'));
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  if (!canView) {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <Card className="p-6 text-danger">{t('expenses.noPermission')}</Card>
      </div>
    );
  }

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-text">{t('expenses.title')}</h1>
          <p className="mt-1 text-sm text-text-muted">{t('expenses.subtitle')}</p>
        </div>
        {canManage ? (
          <Button variant="primary" onClick={openNew}>
            {t('expenses.add')}
          </Button>
        ) : null}
      </div>

      {status ? (
        <div role="status" className="rounded-card border border-border bg-primary-tint px-4 py-3 text-sm text-primary">
          {status}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Card className="p-4">
          <div className="text-sm text-text-muted">{t('expenses.total')}</div>
          <div className="mt-2 text-2xl font-semibold text-text">
            <Money halalas={data?.total_halalas ?? 0} />
          </div>
        </Card>
        <Card className="p-4">
          <div className="text-sm text-text-muted">{t('expenses.totalVat')}</div>
          <div className="mt-2 text-2xl font-semibold text-text">
            <Money halalas={data?.total_vat_halalas ?? 0} />
          </div>
        </Card>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <DateInput label={t('expenses.from')} kind="date" value={fromDate ?? ''} onChange={setFromDate} />
          <DateInput label={t('expenses.to')} kind="date" value={toDate ?? ''} onChange={setToDate} />
          <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
            <span>{t('expenses.category')}</span>
            <select
              className={SELECT}
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">{t('expenses.allCategories')}</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{t(`expenses.categories.${c}`)}</option>
              ))}
            </select>
          </label>
          {branches.length > 0 ? (
            <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
              <span>{t('expenses.branch')}</span>
              <select
                className={SELECT}
                value={branchFilter}
                onChange={(e) => setBranchFilter(e.target.value)}
              >
                <option value="">{t('expenses.allBranches')}</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      </Card>

      {error ? (
        <div role="alert">
          <Card className="p-4 text-danger">{error}</Card>
        </div>
      ) : null}

      {loading ? (
        <div className="flex flex-col gap-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : !data || data.items.length === 0 ? (
        <Card className="p-8">
          <EmptyState
            illustration={<Receipt aria-hidden className="size-10 text-primary" />}
            text={t('expenses.empty')}
            actionLabel={canManage ? t('expenses.add') : undefined}
            onAction={canManage ? openNew : undefined}
          />
        </Card>
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((item) => (
            <Card key={item.id} className="flex flex-wrap items-center justify-between gap-4 p-4">
              <div className="flex items-start gap-3">
                {item.attachment_media_id ? (
                  <MediaImage
                    id={item.attachment_media_id}
                    alt={item.title}
                    className="size-12 rounded-input border border-border object-cover"
                  />
                ) : null}
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-text wrap-break-word">{item.title}</span>
                    <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-xs text-text-muted">
                      {t(`expenses.categories.${item.category}`)}
                    </span>
                    {item.recurring_monthly ? (
                      <span className="rounded-full bg-primary-tint px-2.5 py-0.5 text-xs text-primary">
                        {t('expenses.recurringBadge')}
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-1 text-xs text-text-muted">
                    {item.expense_date}
                    {item.notes ? ` · ${item.notes}` : ''}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4">
                <div className="text-end">
                  <div className="font-semibold text-text">
                    <Money halalas={item.amount_halalas} />
                  </div>
                  {item.vat_halalas > 0 ? (
                    <div className="text-xs text-text-muted">
                      {t('expenses.vatLabel')}: <Money halalas={item.vat_halalas} />
                    </div>
                  ) : null}
                </div>
                {canManage ? (
                  <div className="flex gap-2">
                    <Button variant="secondary" onClick={() => openEdit(item)}>
                      {t('actions.edit', { defaultValue: 'تعديل' })}
                    </Button>
                    <Button variant="danger" onClick={() => void remove(item.id)}>
                      {t('actions.delete')}
                    </Button>
                  </div>
                ) : null}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        title={editing ? t('expenses.edit') : t('expenses.add')}
        confirmLabel={t('actions.save')}
        cancelLabel={t('actions.cancel')}
        onConfirm={submitForm}
      >
        <div className="flex flex-col gap-4">
          {formError ? (
            <div role="alert" className="text-sm text-danger">
              {formError}
            </div>
          ) : null}
          <TextField
            label={t('expenses.titleLabel')}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
            <span>{t('expenses.category')}</span>
            <select
              className={SELECT}
              value={category}
              onChange={(e) => setCategory(e.target.value as ExpenseCategory)}
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{t(`expenses.categories.${c}`)}</option>
              ))}
            </select>
          </label>
          {branches.length > 0 ? (
            <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
              <span>{t('expenses.branch')}</span>
              <select
                className={SELECT}
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
              >
                <option value="">{t('expenses.allBranches')}</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
            </label>
          ) : null}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <TextField
              label={t('expenses.amountLabel')}
              type="number"
              step="0.01"
              min="0.01"
              value={amountSar}
              onChange={(e) => setAmountSar(e.target.value)}
              required
            />
            <TextField
              label={t('expenses.vatLabel')}
              type="number"
              step="0.01"
              min="0"
              value={vatSar}
              onChange={(e) => setVatSar(e.target.value)}
            />
          </div>
          <DateInput
            label={t('expenses.dateLabel')}
            kind="date"
            value={expenseDate ?? ''}
            onChange={setExpenseDate}
          />
          <label className="flex min-h-11 items-center gap-2 text-sm text-text">
            <input
              type="checkbox"
              checked={recurring}
              onChange={(e) => setRecurring(e.target.checked)}
              className="size-5 accent-primary"
            />
            <span>{t('expenses.recurring')}</span>
          </label>
          <ImageInput
            label={t('expenses.attachment')}
            value={attachmentId}
            onChange={(v) => setAttachmentId(v)}
            uploadPath="/expenses/attachments"
          />
          <TextField
            label={t('expenses.notes')}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>
      </Dialog>
    </div>
  );
}
