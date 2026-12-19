import { Button, Card, Money, Skeleton } from '@riwaq/ui';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { ApiError, api } from '../lib/api';

interface PublicQuote {
  shop_name: string;
  quote_number: string;
  customer_name: string;
  status: string;
  valid_until: string;
  subtotal_halalas: number;
  vat_halalas: number;
  gross_halalas: number;
  notes: string;
  items: {
    name: string;
    qty_milli: number;
    unit_price_halalas: number;
    net_halalas: number;
    vat_halalas: number;
    gross_halalas: number;
  }[];
}

export function PublicQuotePage() {
  const { token } = useParams();
  const { t } = useTranslation();
  const [quote, setQuote] = useState<PublicQuote | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true;
    api<PublicQuote>(`/public/q/${token}`, { retry: false })
      .then((res) => {
        if (!active) return;
        setQuote(res);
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
  }, [token, t]);

  async function respond(decision: 'accept' | 'reject') {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api<{ status: string }>(`/public/q/${token}/respond`, {
        method: 'POST',
        body: { decision },
        retry: false,
      });
      setQuote((prev) => (prev ? { ...prev, status: res.status } : prev));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 p-4 md:p-8">
      {loading ? (
        <Skeleton className="h-48 w-full" />
      ) : error && !quote ? (
        <div role="alert">
          <Card className="p-6 text-danger">{error}</Card>
        </div>
      ) : quote ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm text-text-muted">{quote.shop_name}</p>
              <h1 className="text-2xl font-semibold text-text">
                {t('quotes.publicTitle', { number: quote.quote_number })}
              </h1>
            </div>
            <span className="rounded-full bg-primary-tint px-3 py-1 text-sm font-medium text-primary">
              {t(`quotes.statuses.${quote.status}`, { defaultValue: quote.status })}
            </span>
          </div>

          {error ? (
            <div role="alert">
              <Card className="p-4 text-danger">{error}</Card>
            </div>
          ) : null}

          <Card className="p-4">
            <div className="flex flex-wrap justify-between gap-2 text-sm text-text-muted">
              <span>{t('quotes.customerName')}: {quote.customer_name}</span>
              <span>{t('quotes.validUntil')}: {quote.valid_until}</span>
            </div>
            <div className="mt-4 divide-y divide-border">
              {quote.items.map((it, idx) => (
                <div key={idx} className="flex items-center justify-between gap-4 py-3">
                  <div>
                    <div className="font-medium text-text wrap-break-word">{it.name}</div>
                    <div className="text-xs text-text-muted">
                      {(it.qty_milli / 1000).toFixed(2)} × <Money halalas={it.unit_price_halalas} />
                    </div>
                  </div>
                  <div className="font-semibold text-text">
                    <Money halalas={it.gross_halalas} />
                  </div>
                </div>
              ))}
            </div>
            <div className="mt-4 border-t border-border pt-4 text-sm">
              <div className="flex justify-between py-1 text-text-muted">
                <span>{t('quotes.subtotal')}</span>
                <Money halalas={quote.subtotal_halalas} />
              </div>
              <div className="flex justify-between py-1 text-text-muted">
                <span>{t('quotes.vat')}</span>
                <Money halalas={quote.vat_halalas} />
              </div>
              <div className="flex justify-between py-2 text-base font-semibold text-text">
                <span>{t('quotes.total')}</span>
                <Money halalas={quote.gross_halalas} />
              </div>
            </div>
          </Card>

          {quote.status === 'draft' || quote.status === 'sent' ? (
            <div className="flex flex-wrap gap-3">
              <Button variant="primary" disabled={busy} onClick={() => void respond('accept')}>
                {t('quotes.accept')}
              </Button>
              <Button variant="danger" disabled={busy} onClick={() => void respond('reject')}>
                {t('quotes.reject')}
              </Button>
            </div>
          ) : null}
        </>
      ) : null}
    </main>
  );
}
