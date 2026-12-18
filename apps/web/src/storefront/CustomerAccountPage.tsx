import { Button, Card, Chip, TextField } from '@riwaq/ui';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError } from '../lib/api';
import { normalizeDigits } from '../lib/digits';
import { formatPublicPrice } from './format';

interface CustomerMe {
  customer: { id: string; name: string; phone: string };
  loyalty: {
    points: number;
    cards: { id: string; name: string; stamps: number; needed: number; ready: boolean }[];
  };
  orders: { id: string; order_number: number; status: string; gross: number }[];
}

interface AddressRow {
  id: string;
  label: string;
  address: string;
  notes: string;
}

const TOKEN_KEY = (slug: string) => `riwaq_cust_${slug}`;
const TABS = ['orders', 'loyalty', 'addresses'] as const;

/** M13.5 Part B (PRD 13.7): optional phone-OTP customer account /s/:slug/account. */
export function CustomerAccountPage() {
  const { t } = useTranslation();
  const { slug = '' } = useParams();

  const [token, setToken] = useState<string>(() => localStorage.getItem(TOKEN_KEY(slug)) ?? '');
  const [phone, setPhone] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [me, setMe] = useState<CustomerMe | null>(null);
  const [addresses, setAddresses] = useState<AddressRow[]>([]);
  const [tab, setTab] = useState<(typeof TABS)[number]>('orders');
  const [label, setLabel] = useState('');
  const [address, setAddress] = useState('');

  const custFetch = useCallback(async <T,>(path: string, init?: RequestInit): Promise<T> => {
    const res = await fetch(`/api/v1/public/s/${encodeURIComponent(slug)}/customer${path}`, {
      ...init,
      headers: {
        'content-type': 'application/json',
        ...(token ? { authorization: `Bearer ${token}` } : {}),
        ...(init?.headers ?? {}),
      },
    });
    if (!res.ok) {
      const body = (await res.json().catch(() => ({}))) as { code?: string; message?: string };
      throw new ApiError(res.status, body.code ?? 'ERR', body.message ?? t('errors.unexpected'));
    }
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  }, [slug, t, token]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    void (async () => {
      try {
        const [m, a] = await Promise.all([
          custFetch<CustomerMe>('/me'),
          custFetch<{ items: AddressRow[] }>('/addresses'),
        ]);
        if (!active) return;
        setMe(m);
        setAddresses(a.items);
      } catch {
        if (!active) return;
        localStorage.removeItem(TOKEN_KEY(slug));
        setToken('');
      }
    })();
    return () => { active = false; };
  }, [custFetch, slug, token]);

  async function sendOtp() {
    setError('');
    const p = normalizeDigits(phone);
    if (!/^05\d{8}$/.test(p)) {
      setError(t('publicMenu.phoneError'));
      return;
    }
    try {
      await custFetch('/auth/request-otp', { method: 'POST', body: JSON.stringify({ phone: p }) });
      setOtpSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function verifyOtp() {
    setError('');
    const p = normalizeDigits(phone);
    try {
      const res = await custFetch<{ access_token: string }>('/auth/verify-otp', {
        method: 'POST',
        body: JSON.stringify({ phone: p, code: normalizeDigits(code), name: name.trim() || null }),
      });
      localStorage.setItem(TOKEN_KEY(slug), res.access_token);
      setToken(res.access_token);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function addAddress() {
    setError('');
    if (!label.trim() || address.trim().length < 3) {
      setError(t('errors.required'));
      return;
    }
    try {
      const created = await custFetch<AddressRow>('/addresses', {
        method: 'POST',
        body: JSON.stringify({ label: label.trim(), address: address.trim() }),
      });
      setAddresses((prev) => [created, ...prev]);
      setLabel('');
      setAddress('');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function deleteAddress(id: string) {
    await custFetch(`/addresses/${id}`, { method: 'DELETE' });
    setAddresses((prev) => prev.filter((a) => a.id !== id));
  }

  function signOut() {
    localStorage.removeItem(TOKEN_KEY(slug));
    setToken('');
    setMe(null);
    setOtpSent(false);
  }

  if (!token || !me) {
    return (
      <main className="mx-auto flex max-w-md flex-col gap-4 p-4">
        <h1 className="text-2xl font-semibold text-text">{t('customerAccount.title')}</h1>
        <Card className="flex flex-col gap-3">
          <h2 className="text-lg font-medium text-text">{t('customerAccount.loginTitle')}</h2>
          <TextField
            label={t('publicMenu.customerPhone')}
            hint={t('auth.phoneHint')}
            inputMode="tel"
            dir="ltr"
            value={phone}
            onChange={(e) => { setPhone(e.target.value); setError(''); }}
          />
          {otpSent ? (
            <>
              <TextField
                label={t('customerAccount.otpLabel')}
                inputMode="numeric"
                dir="ltr"
                value={code}
                onChange={(e) => { setCode(e.target.value); setError(''); }}
              />
              <TextField
                label={t('customerAccount.nameLabel')}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <Button onClick={() => void verifyOtp()}>{t('customerAccount.verifyOtp')}</Button>
            </>
          ) : (
            <Button onClick={() => void sendOtp()}>{t('customerAccount.sendOtp')}</Button>
          )}
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
        </Card>
        <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
          {t('payAtTable.backToMenu')}
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold text-text">{me.customer.name}</h1>
          <p dir="ltr" className="text-sm text-text-muted">{me.customer.phone}</p>
        </div>
        <Button variant="secondary" onClick={signOut}>{t('customerAccount.logout')}</Button>
      </div>

      <div className="flex gap-2" role="tablist">
        {TABS.map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`min-h-11 flex-1 rounded-button border px-3 text-sm font-medium ${
              tab === key
                ? 'border-primary bg-primary-tint text-primary'
                : 'border-border bg-surface text-text hover:bg-surface-2'
            }`}
          >
            {t(key === 'orders' ? 'customerAccount.tabOrders' : key === 'loyalty' ? 'customerAccount.tabLoyalty' : 'customerAccount.tabAddresses')}
          </button>
        ))}
      </div>

      {tab === 'orders' ? (
        <Card className="flex flex-col gap-2">
          {me.orders.length === 0 ? (
            <p className="text-text-muted">{t('customerAccount.noOrders')}</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {me.orders.map((o) => (
                <li key={o.id} className="flex items-center justify-between border-b border-border pb-2">
                  <Link to={`/s/${slug}/orders/${o.order_number}`} className="font-medium text-primary underline">
                    {t('onlineOrders.orderNumber', { number: o.order_number })}
                  </Link>
                  <div className="flex items-center gap-2">
                    <Chip tone="info">{t(`trackOrder.status.${o.status}`)}</Chip>
                    <span dir="ltr" className="tabular-nums text-sm text-text">
                      {formatPublicPrice(o.gross, false)} {t('publicMenu.currency')}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      {tab === 'loyalty' ? (
        <Card className="flex flex-col gap-3">
          <p className="text-lg font-semibold text-primary">
            {t('customerAccount.points', { count: me.loyalty.points })}
          </p>
          {me.loyalty.cards.map((c) => (
            <div key={c.id} className="flex items-center justify-between border-t border-border pt-2">
              <span className="text-text wrap-break-word">{c.name}</span>
              <Chip tone={c.ready ? 'success' : 'neutral'}>
                {t('loyalty.customer.stamps', { stamps: c.stamps, needed: c.needed })}
              </Chip>
            </div>
          ))}
        </Card>
      ) : null}

      {tab === 'addresses' ? (
        <Card className="flex flex-col gap-3">
          <TextField label={t('customerAccount.addressLabel')} value={label} onChange={(e) => setLabel(e.target.value)} />
          <TextField label={t('customerAccount.addressText')} value={address} onChange={(e) => setAddress(e.target.value)} />
          <Button variant="secondary" onClick={() => void addAddress()}>{t('customerAccount.addAddress')}</Button>
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          {addresses.length === 0 ? (
            <p className="text-text-muted">{t('customerAccount.noAddresses')}</p>
          ) : (
            <ul className="flex flex-col gap-2 border-t border-border pt-2">
              {addresses.map((a) => (
                <li key={a.id} className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-text">{a.label}</p>
                    <p className="text-sm text-text-muted wrap-break-word">{a.address}</p>
                  </div>
                  <Button variant="ghost" onClick={() => void deleteAddress(a.id)}>
                    {t('customerAccount.deleteAddress')}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
        {t('payAtTable.backToMenu')}
      </Link>
    </main>
  );
}
