import { Button, Card, Dialog, EmptyState, Money, Skeleton, TextField } from '@riwaq/ui';
import { FileText } from '@phosphor-icons/react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api, apiBlob } from '../lib/api';
import { useSession } from '../lib/session';
import { DateInput } from '../renderer/DateInput';

interface QuoteItem {
  id: string;
  quote_number: string;
  public_token: string;
  customer_name: string;
  customer_phone: string;
  status: 'draft' | 'sent' | 'accepted' | 'rejected' | 'expired' | 'converted';
  valid_until: string;
  subtotal_halalas: number;
  vat_halalas: number;
  gross_halalas: number;
  converted_order_id: string | null;
  notes: string;
}

interface CatalogProduct {
  id: string;
  name: string;
  price: number;
}

const SELECT = 'min-h-11 w-full rounded-field border border-border-input bg-surface px-3 text-base text-text';

function defaultValidUntil(): string {
  const d = new Date(Date.now() + 14 * 86400 * 1000);
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh' }).format(d);
}

export function QuotesPage() {
  const { t } = useTranslation();
  const me = useSession((s) => s.me);
  const canManage = me?.permissions.includes('orders.manage') ?? true;
  const canSell = me?.permissions.includes('pos.sell') ?? true;

  const [items, setItems] = useState<QuoteItem[]>([]);
  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [open, setOpen] = useState(false);
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [validUntil, setValidUntil] = useState<string | null>(defaultValidUntil());
  const [productId, setProductId] = useState('');
  const [qty, setQty] = useState('1');
  const [notes, setNotes] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  const fetchAll = useCallback(async () => {
    const [qRes, catRes] = await Promise.all([
      api<{ items: QuoteItem[] }>('/quotes'),
      api<{ products: CatalogProduct[] }>('/catalog').catch(() => ({ products: [] })),
    ]);
    return { quotes: qRes.items ?? [], products: catRes.products ?? [] };
  }, []);

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchAll();
      setItems(res.quotes);
      setProducts(res.products);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setLoading(false);
    }
  }, [fetchAll, t]);

  useEffect(() => {
    if (!canManage) return;
    let active = true;
    fetchAll()
      .then((res) => {
        if (!active) return;
        setItems(res.quotes);
        setProducts(res.products);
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
  }, [canManage, fetchAll, t]);

  function openCreate() {
    setCustomerName('');
    setCustomerPhone('');
    setValidUntil(defaultValidUntil());
    setProductId(products[0]?.id ?? '');
    setQty('1');
    setNotes('');
    setFormError(null);
    setOpen(true);
  }

  async function submitQuote(): Promise<boolean> {
    const qtyNum = Number(qty);
    if (!customerName.trim() || !validUntil || !productId || !Number.isFinite(qtyNum) || qtyNum <= 0) {
      setFormError(t('errors.unexpected'));
      return false;
    }
    try {
      await api('/quotes', {
        method: 'POST',
        body: {
          customer_name: customerName.trim(),
          customer_phone: customerPhone.trim(),
          valid_until: validUntil,
          notes: notes.trim(),
          items: [{ product_id: productId, qty_milli: Math.round(qtyNum * 1000) }],
        },
      });
      setOpen(false);
      setStatusMsg(t('quotes.created'));
      await reload();
      return true;
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  async function markSent(id: string) {
    try {
      await api(`/quotes/${id}`, { method: 'PATCH', body: { status: 'sent' } });
      setStatusMsg(t('quotes.sentSuccess'));
      await reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function convert(id: string) {
    try {
      await api(`/quotes/${id}/convert`, { method: 'POST', body: { payment_method: 'transfer' } });
      setStatusMsg(t('quotes.convertedSuccess'));
      await reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function downloadPdf(q: QuoteItem) {
    try {
      const blob = await apiBlob(`/quotes/${q.id}/pdf`);
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `quote-${q.quote_number}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function copyLink(token: string) {
    const url = `${window.location.origin}/q/${token}`;
    await navigator.clipboard?.writeText(url).catch(() => {});
    setStatusMsg(t('quotes.copied'));
  }

  if (!canManage) {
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
          <h1 className="text-2xl font-semibold text-text">{t('quotes.title')}</h1>
          <p className="mt-1 text-sm text-text-muted">{t('quotes.subtitle')}</p>
        </div>
        <Button variant="primary" onClick={openCreate}>
          {t('quotes.add')}
        </Button>
      </div>

      {statusMsg ? (
        <div role="status" className="rounded-card border border-border bg-primary-tint px-4 py-3 text-sm text-primary">
          {statusMsg}
        </div>
      ) : null}

      {error ? (
        <div role="alert">
          <Card className="p-4 text-danger">{error}</Card>
        </div>
      ) : null}

      {loading ? (
        <Skeleton className="h-24 w-full" />
      ) : items.length === 0 ? (
        <Card className="p-8">
          <EmptyState
            illustration={<FileText aria-hidden className="size-10 text-primary" />}
            text={t('quotes.empty')}
            actionLabel={t('quotes.add')}
            onAction={openCreate}
          />
        </Card>
      ) : (
        <div className="flex flex-col gap-3">
          {items.map((q) => (
            <Card key={q.id} className="flex flex-wrap items-center justify-between gap-4 p-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-text">{q.quote_number}</span>
                  <span className="text-text wrap-break-word">{q.customer_name}</span>
                  <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-xs text-text-muted">
                    {t(`quotes.statuses.${q.status}`)}
                  </span>
                </div>
                <div className="mt-1 text-xs text-text-muted">
                  {t('quotes.validUntil')}: {q.valid_until}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="me-2 font-semibold text-text">
                  <Money halalas={q.gross_halalas} />
                </div>
                <Button variant="secondary" onClick={() => void copyLink(q.public_token)}>
                  {t('quotes.copyLink')}
                </Button>
                <Button variant="secondary" onClick={() => void downloadPdf(q)}>
                  {t('quotes.pdf')}
                </Button>
                {q.status === 'draft' ? (
                  <Button variant="secondary" onClick={() => void markSent(q.id)}>
                    {t('quotes.send')}
                  </Button>
                ) : null}
                {q.status === 'accepted' && canSell ? (
                  <Button variant="primary" onClick={() => void convert(q.id)}>
                    {t('quotes.convert')}
                  </Button>
                ) : null}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={open}
        onOpenChange={setOpen}
        title={t('quotes.add')}
        confirmLabel={t('actions.save')}
        cancelLabel={t('actions.cancel')}
        onConfirm={submitQuote}
      >
        <div className="flex flex-col gap-4">
          {formError ? <div role="alert" className="text-sm text-danger">{formError}</div> : null}
          <TextField
            label={t('quotes.customerName')}
            value={customerName}
            onChange={(e) => setCustomerName(e.target.value)}
            required
          />
          <TextField
            label={t('quotes.customerPhone')}
            value={customerPhone}
            onChange={(e) => setCustomerPhone(e.target.value)}
          />
          <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
            <span>{t('quotes.product')}</span>
            <select className={SELECT} value={productId} onChange={(e) => setProductId(e.target.value)}>
              {products.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>
          <TextField
            label={t('quotes.qty')}
            type="number"
            min="1"
            step="1"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            required
          />
          <DateInput
            label={t('quotes.validUntil')}
            kind="date"
            value={validUntil ?? ''}
            onChange={setValidUntil}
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
