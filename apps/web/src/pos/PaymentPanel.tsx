import { Button, Money, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { halalasToInput, parseRiyals } from '../renderer/format';
import type { Sale } from './api';
import { useCart } from './cart';
import { useSession } from '../lib/session';
import { enqueueSale, isNetworkError } from '../offline/outbox';
import { useConfig } from '../renderer/data';
import { posLayout, type PayMethod } from './layout';
import { useCustomerOptions } from '../credit/api';
import { Link } from 'react-router';
import { useCustomerPoints, useLoyalty } from '../loyalty/api';
import { computeLine } from './money';

type Method = PayMethod;
const QUICK = [1000, 5000, 10000, 50000]; // 10, 50, 100, 500 riyals

/** Payment: cash defaults to the exact amount so a simple sale is three taps (PRD 1.4). */
export function PaymentPanel({ total: cartTotal, onPaid, onQueued, onCancel, ticket, inclusive }: {
  total: number;
  /** M12.2: given for the cart's own items only: a full stamp card can make one of them free. */
  inclusive?: boolean;
  /** M10.4: a table's order — its items (all, or some) and, when split equally, the shares. */
  ticket?: { id: string; itemIds?: string[]; shares?: number[] };
  onPaid: (sale: Sale) => void;
  onQueued: (lines: { name: string; qtyMilli: number; price: number }[]) => void;
  onCancel: () => void;
}) {
  const tenantId = useSession((s) => s.me?.tenant.id ?? '');
  const { t } = useTranslation();
  const { lines, idempotencyKey, reset, payFor } = useCart();
  const partOnly = payFor?.part === 'deposit' || payFor?.part === 'remaining';
  const methods = posLayout(useConfig().data?.config).paymentMethods; // M7.7a: chosen in the designer
  const [method, setMethod] = useState<Method>(methods[0] ?? 'cash');
  const [tenderedText, setTenderedText] = useState(halalasToInput(cartTotal));
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const tendered = parseRiyals(tenderedText);
  // M12.1: with the points program on, the cashier may pick the customer (they earn points)
  // and pay part of the sale with their points. Not for a bill split into equal shares.
  const program = useLoyalty().data;
  const loyaltyOn = ((program?.enabled ?? false) || (program?.stamp_cards ?? 0) > 0) && !ticket?.shares;
  // M9.5c: «آجل» is written in the customer's credit book, so it needs the customer.
  const customers = useCustomerOptions(method === 'credit' || loyaltyOn);
  const [customerId, setCustomerId] = useState('');
  const points = useCustomerPoints(loyaltyOn ? customerId : '');
  const [usePoints, setUsePoints] = useState(false);
  // M12.2: the customer's full stamp card whose product is in the cart; the cheapest such
  // unit becomes free (the server applies the same rule and refuses anything else).
  const [useReward, setUseReward] = useState(false);
  const reward = (() => {
    if (inclusive === undefined || partOnly || ticket) return null;
    for (const card of points.data?.cards ?? []) {
      if (!card.ready) continue;
      const match = lines.filter((l) => l.qtyMilli >= 1000 && (l.product.id === card.product_id || (card.category_id !== null && l.product.category_id === card.category_id)));
      if (match.length === 0) continue;
      const line = match.reduce((a, b) => (b.product.price < a.product.price ? b : a));
      const base = { unitPrice: line.product.price, qtyMilli: line.qtyMilli, taxBp: line.product.tax_bp };
      const off = computeLine(base, inclusive).gross - computeLine({ ...base, discount: line.product.price }, inclusive).gross;
      return { card, off };
    }
    return null;
  })();
  const total = cartTotal - (reward && useReward ? reward.off : 0);
  const worth = points.data?.value ?? 0; // what the customer's points pay, in halalas
  const pointsPart = loyaltyOn && usePoints ? Math.min(worth, total) : 0;
  const due = total - pointsPart; // what the chosen method pays
  const change = method === 'cash' && tendered !== null ? tendered - due : 0;

  async function confirm() {
    if (method === 'cash' && !ticket?.shares && due > 0 && (tendered === null || tendered < due)) {
      setError(t('pos.tenderedLow'));
      return;
    }
    if (method === 'credit' && !customerId) {
      setError(t('pos.customerRequired'));
      return;
    }
    setBusy(true);
    setError(undefined);
    const body = {
      idempotency_key: idempotencyKey,
      order_type: 'takeaway',
      // M9.3: a deposit or the remaining amount is one line the server builds from the order.
      items: partOnly || ticket ? [] : lines.map((l) => ({ product_id: l.product.id, qty_milli: l.qtyMilli })),
      payments: ticket?.shares
        ? ticket.shares.map((amount) => ({ method, amount, ...(method === 'cash' ? { tendered: amount } : {}) }))
        : [
            ...(pointsPart > 0 ? [{ method: 'points', amount: pointsPart }] : []),
            // A free item can bring the sale to zero: one payment of 0 still records how.
            ...(due > 0 || pointsPart === 0 ? [{ method, amount: due, ...(method === 'cash' ? { tendered } : {}) }] : []),
          ],
      ...(ticket ? { ticket_id: ticket.id, order_type: 'dine_in', ...(ticket.itemIds ? { ticket_items: ticket.itemIds } : {}) } : {}),
      ...(payFor ? { record_id: payFor.id } : {}),
      ...(partOnly ? { record_part: payFor?.part } : {}),
      ...(customerId && (method === 'credit' || loyaltyOn) ? { customer_id: customerId } : {}),
      ...(reward && useReward ? { reward_id: reward.card.id } : {}),
    };
    const queue = async () => {
      // Offline: keep the sale on this device with its key; it is sent when back online.
      await enqueueSale(tenantId, body);
      const summary = lines.map((l) => ({ name: l.product.name, qtyMilli: l.qtyMilli, price: l.product.price }));
      reset();
      onQueued(summary);
    };
    try {
      if (!navigator.onLine) {
        await queue();
        return;
      }
      const sale = await api<Sale>('/sales', { method: 'POST', body });
      reset();
      onPaid(sale);
    } catch (err) {
      // Same key on retry: the server returns the original sale, never a second one.
      if (isNetworkError(err)) await queue();
      else setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={t('pos.method')} className="flex min-h-full flex-col gap-4 rounded-card border border-border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-lg font-semibold text-text">{t('pos.due')}</h2>
        <span className="font-display text-4xl text-text"><Money halalas={total} /></span>
      </div>
      {pointsPart > 0 ? (
        <p className="flex flex-wrap items-baseline justify-between gap-x-4 text-text" aria-live="polite">
          <span>{t('pos.afterPoints')}</span>
          <Money halalas={due} />
        </p>
      ) : null}
      <div role="radiogroup" aria-label={t('pos.method')} className={`grid gap-2 ${methods.length === 1 ? 'grid-cols-1' : methods.length === 2 || methods.length === 4 ? 'grid-cols-2' : 'grid-cols-3'}`}>
        {methods.map((m) => (
          <button key={m} type="button" role="radio" aria-checked={method === m} onClick={() => setMethod(m)}
            className="min-h-14 rounded-button border border-border-input text-base text-text aria-checked:border-primary aria-checked:bg-primary-tint aria-checked:text-primary">
            {t(`pos.${m}`)}
          </button>
        ))}
      </div>
      {ticket?.shares ? (
        <ul className="flex flex-col gap-1">
          {ticket.shares.map((share, i) => (
            <li key={i} className="flex items-baseline justify-between text-text">
              <span>{t('tables.pay.person', { n: i + 1 })}</span>
              <Money halalas={share} />
            </li>
          ))}
        </ul>
      ) : null}
      {method === 'cash' && !ticket?.shares && due > 0 ? (
        <div className="flex flex-col gap-3">
          <TextField label={t('pos.tendered')} inputMode="decimal" dir="ltr" value={tenderedText}
            onChange={(e) => setTenderedText(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" className="grow" onClick={() => setTenderedText(halalasToInput(due))}>{t('pos.exact')}</Button>
            {QUICK.map((q) => (
              <Button key={q} variant="secondary" className="grow" onClick={() => setTenderedText(halalasToInput(q))}>
                <span className="tabular">{q / 100}</span>
              </Button>
            ))}
          </div>
          <p className="flex items-baseline justify-between text-lg" aria-live="polite">
            <span className="text-text-muted">{t('pos.change')}</span>
            <Money halalas={Math.max(change, 0)} />
          </p>
        </div>
      ) : null}
      {method === 'credit' || loyaltyOn ? (
        customers.data && customers.data.items.length === 0 ? (
          <p className="flex flex-wrap items-center gap-3 text-text">
            {t('pos.noCustomers')}
            <Link to="/app/customers/new" className="inline-flex min-h-11 items-center text-primary underline">{t('pos.addCustomer')}</Link>
          </p>
        ) : (
          <label className="flex flex-col gap-1 text-sm text-text">
            {t(method === 'credit' ? 'pos.customer' : 'pos.customerPoints')}
            <select value={customerId} onChange={(e) => { setCustomerId(e.target.value); setUsePoints(false); setUseReward(false); setError(undefined); }}
              className="min-h-14 rounded-field border border-border-input bg-surface px-3 text-base text-text">
              <option value="">{t(method === 'credit' ? 'pos.pickCustomer' : 'pos.noCustomer')}</option>
              {(customers.data?.items ?? []).map((c) => <option key={c.id} value={c.id}>{c.data.name}</option>)}
            </select>
          </label>
        )
      ) : null}
      {loyaltyOn && customerId && points.data ? (
        <div className="flex flex-col gap-2 text-text">
          {reward ? (
            <label className="flex min-h-11 items-center gap-2">
              <input type="checkbox" checked={useReward} onChange={(e) => {
                setUseReward(e.target.checked);
                setUsePoints(false);
                setTenderedText(halalasToInput(cartTotal - (e.target.checked ? reward.off : 0)));
              }} className="size-5 accent-primary" />
              <span className="wrap-break-word">{t('pos.useReward', { name: reward.card.name })}</span>
            </label>
          ) : null}
          {points.data.enabled ? <p className="flex flex-wrap items-baseline gap-x-2">
            <span>{t('pos.pointsBalance', { count: points.data.balance })}</span>
            <span className="text-text-muted">{t('pos.pointsWorth')} <Money halalas={points.data.value} /></span>
          </p> : null}
          {points.data.enabled && points.data.value > 0 ? (
            <label className="flex min-h-11 items-center gap-2">
              <input type="checkbox" checked={usePoints} onChange={(e) => {
                setUsePoints(e.target.checked);
                const part = e.target.checked ? Math.min(worth, total) : 0;
                setTenderedText(halalasToInput(total - part));
              }} className="size-5 accent-primary" />
              {t('pos.usePoints')}
            </label>
          ) : null}
        </div>
      ) : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <div className="mt-auto flex flex-col gap-2">
        <Button size="pos" loading={busy} onClick={confirm}>{busy ? t('pos.paying') : t('pos.confirmPay')}</Button>
        <Button variant="ghost" onClick={onCancel} disabled={busy}>{t('actions.cancel')}</Button>
      </div>
    </section>
  );
}
