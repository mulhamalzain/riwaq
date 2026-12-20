import { MagnifyingGlass, Minus, Plus, Trash } from '@phosphor-icons/react';
import { Button, Card, Dialog, IconButton, Money, Skeleton, TextField } from '@riwaq/ui';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import { useRefreshTables, useTables, useTicket } from '../tables/api';
import { TicketPanel } from '../tables/TicketPanel';
import { TicketPay, type TicketPayment } from '../tables/TicketPay';
import { ApiError, api } from '../lib/api';
import { moduleOn } from '../lib/modules';
import { useConfig, useItemWords } from '../renderer/data';
import { MediaImage } from '../renderer/media';
import { StarterItems } from '../renderer/StarterItems';
import { parseRiyals } from '../renderer/format';
import { useCatalog, useCurrentShift, useRefreshPos, type Catalog, type Sale } from './api';
import { useCart, type PayFor } from './cart';
import { orderCategories, posLayout, type CardSize } from './layout';
import { computeTotals } from './money';
import { pricedCart, useLivePromotions } from './promotions';
import { PaymentPanel } from './PaymentPanel';
import { Receipt } from './Receipt';
import { matches } from './search';
import { ScanDetector, formatKilos, parseKilos } from './weigh';
import type { Product } from './api';
import { useSession } from '../lib/session';
import { ConnectionStatus } from '../offline/ConnectionStatus';

function OpenShift({ onOpened }: { onOpened: () => void }) {
  const { t } = useTranslation();
  const [value, setValue] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const amount = parseRiyals(value || '0');
    if (amount === null || amount < 0) {
      setError(t('errors.required'));
      return;
    }
    setBusy(true);
    try {
      await api('/shifts/open', { method: 'POST', body: { opening_float: amount } });
      onOpened();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex max-w-sm flex-col gap-6 px-4 py-10">
      <div>
        <h1 className="text-2xl text-text">{t('pos.openShiftTitle')}</h1>
        <p className="text-text-muted">{t('pos.openShiftIntro')}</p>
      </div>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <TextField label={t('pos.openingFloat')} inputMode="decimal" dir="ltr" value={value}
          onChange={(e) => setValue(e.target.value)} error={error} autoFocus />
        <Button type="submit" size="pos" loading={busy}>{t('pos.openShift')}</Button>
      </form>
    </main>
  );
}

/** Card size from the designer (M7.7a). Every size keeps cashier touch targets large (PRD 6). */
const GRID: Record<CardSize, { list: string; card: string; name: string }> = {
  small: { list: 'grid-cols-3 sm:grid-cols-4 xl:grid-cols-6', card: 'min-h-20', name: 'text-sm' },
  medium: { list: 'grid-cols-2 sm:grid-cols-3 xl:grid-cols-4', card: 'min-h-24', name: 'text-base' },
  large: { list: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-3', card: 'min-h-32', name: 'text-lg' },
};

/** M7.7e: the cashier module was turned off in the designer. */
function ModuleOff() {
  const { t } = useTranslation();
  const canDesign = useSession((st) => st.me?.permissions.includes('builder.edit') ?? false);
  return (
    <main className="mx-auto flex max-w-sm flex-col gap-4 px-4 py-10">
      <h1 className="text-2xl text-text">{t('pos.title')}</h1>
      <p role="status" className="text-text">{t('pos.moduleOff')}</p>
      {canDesign ? (
        <Link to="/designer" className="inline-flex min-h-11 items-center self-start rounded-button bg-primary px-4 font-medium text-on-primary hover:bg-primary-pressed">
          {t('pos.openDesigner')}
        </Link>
      ) : null}
    </main>
  );
}

/** M9.5a: the cashier types the weight shown on the scale; the price is per kilo. */
function WeightDialog() {
  const { weighing, lines } = useCart();
  if (!weighing) return null;
  const current = lines.find((l) => l.product.id === weighing.id)?.qtyMilli;
  return <WeightForm key={weighing.id} weighing={weighing} current={current} />;
}

function WeightForm({ weighing, current }: { weighing: Product; current?: number }) {
  const { t } = useTranslation();
  const { setWeighing, add } = useCart();
  const [text, setText] = useState(current ? formatKilos(current) : '');
  const [error, setError] = useState<string>();
  const grams = parseKilos(text);
  return (
    <Dialog open onOpenChange={(open) => { if (!open) setWeighing(null); }}
      title={t('pos.weighTitle', { name: weighing.name })} confirmLabel={t('pos.weighAdd')} cancelLabel={t('actions.cancel')}
      onConfirm={() => {
        if (grams === null) {
          setError(t('pos.weightError'));
          return false;
        }
        add(weighing, grams);
        setWeighing(null);
        return true;
      }}>
      <div className="flex flex-col gap-3 p-1">
        <TextField label={t('pos.weightLabel')} hint={t('pos.weightHint')} inputMode="decimal" dir="ltr" autoFocus
          value={text} error={error} onChange={(e) => { setText(e.target.value); setError(undefined); }} />
        <Button
          type="button"
          variant="secondary"
          onClick={async () => {
            try {
              const res = await api<{ weight_grams: number }>('/devices/scale/read', {
                method: 'POST',
                body: { unit_price_halalas: weighing.price },
              });
              setText((res.weight_grams / 1000).toFixed(3));
              setError(undefined);
            } catch (e) {
              setError(e instanceof ApiError ? e.message : t('pos.weightError'));
            }
          }}
        >
          {t('pos.readScale')}
        </Button>
        <p className="flex items-baseline justify-between gap-3 text-text">
          <span className="text-text-muted">{t('pos.weighPrice', { price: (weighing.price / 100).toFixed(2) })}</span>
          <Money halalas={grams === null ? 0 : Math.round((weighing.price * grams) / 1000)} className="text-lg font-semibold" />
        </p>
      </div>
    </Dialog>
  );
}

function ProductGrid({ catalog }: { catalog: Catalog }) {
  const { t } = useTranslation();
  const layout = posLayout(useConfig().data?.config);
  const grid = GRID[layout.cardSize];
  const canAdd = useSession((s) => s.me?.permissions.includes('catalog.edit') ?? false);
  const words = useItemWords();
  const categories = orderCategories(catalog.categories, layout.categoryOrder);
  const add = useCart((s) => s.add);
  const setWeighing = useCart((s) => s.setWeighing);
  const [category, setCategory] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [notice, setNotice] = useState('');
  const pick = (p: Product) => (p.kind === 'weighed' ? setWeighing(p) : add(p));
  const byBarcode = useMemo(
    () => new Map(catalog.products.filter((p) => p.available && p.barcode).map((p) => [p.barcode!, p])),
    [catalog.products],
  );
  const scanCode = (code: string) => {
    const found = byBarcode.get(code);
    setQuery('');
    if (!found) {
      setNotice(t('pos.unknownBarcode', { code }));
      return;
    }
    pick(found);
    setNotice(t('pos.scanned', { name: found.name }));
  };
  const scanRef = useRef(scanCode);
  useEffect(() => {
    scanRef.current = scanCode;
  });
  // A barcode reader is a fast keyboard ending with Enter: works without focusing the search box.
  useEffect(() => {
    const detector = new ScanDetector();
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as Element | null)?.closest?.('[role="dialog"]')) return;
      const code = detector.feed(e.key, e.timeStamp);
      if (code) {
        e.preventDefault();
        scanRef.current(code);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);
  const visible = catalog.products.filter(
    (p) => p.available && (category === null || p.category_id === category) && (matches(p.name, query) || p.barcode === query.trim()),
  );

  return (
    <section aria-label={t('pos.title')} className="flex min-w-0 flex-col gap-3">
      <label className="relative block">
        <span className="sr-only">{t('pos.search', words)}</span>
        <MagnifyingGlass aria-hidden className="pointer-events-none absolute start-3 top-1/2 size-5 -translate-y-1/2 text-text-muted" />
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('pos.search', words)}
          onKeyDown={(e) => {
            // A typed barcode followed by Enter adds the product, like a reader.
            if (e.key === 'Enter' && byBarcode.has(query.trim())) {
              e.preventDefault();
              scanCode(query.trim());
            }
          }}
          className="min-h-11 w-full rounded-field border border-border-input bg-surface ps-10 pe-3 text-base text-text" />
      </label>
      <p role="status" className={notice ? 'text-sm text-text wrap-break-word' : 'sr-only'}>{notice}</p>
      <div role="group" aria-label={t('pos.search', words)} className="flex flex-wrap gap-2">
        {[{ id: null, name: t('pos.all') }, ...categories].map((c) => (
          <button key={c.id ?? 'all'} type="button" aria-pressed={category === c.id} onClick={() => setCategory(c.id)}
            className="min-h-11 shrink-0 rounded-full border border-border px-4 text-sm text-text aria-pressed:border-primary aria-pressed:bg-primary-tint aria-pressed:text-primary">
            {c.name}
          </button>
        ))}
      </div>
      {catalog.products.length === 0 ? (
        <Card className="flex flex-col items-center gap-4 p-8 text-center">
          <p className="text-text-muted">{t(canAdd ? 'pos.noProducts' : 'pos.noProductsAsk', words)}</p>
          {canAdd ? (
            <>
              <Link to="/app/products/new" className="inline-flex min-h-14 items-center rounded-button bg-primary px-6 font-medium text-on-primary hover:bg-primary-pressed">
                {t('renderer.addNamed', { name: words.item })}
              </Link>
              <StarterItems />
            </>
          ) : null}
        </Card>
      ) : visible.length === 0 ? (
        <p className="py-8 text-center text-text-muted">{t('pos.noResults')}</p>
      ) : (
        <ul data-card-size={layout.cardSize} className={`grid gap-3 ${grid.list}`}>
          {visible.map((p) => (
            <li key={p.id}>
              <button type="button" onClick={() => pick(p)}
                className={`flex ${grid.card} w-full flex-col items-start justify-between gap-2 rounded-card border border-border bg-surface p-3 text-start shadow-1 transition-transform duration-[var(--dur-press)] ease-riwaq hover:border-primary active:scale-[.98]`}>
                <MediaImage id={p.image} alt="" className="h-20 w-full rounded-field object-cover" />
                <span className={`${grid.name} font-medium text-text`}>{p.name}</span>
                <span className="flex flex-wrap items-baseline gap-x-1 text-text-muted">
                  <Money halalas={p.price} className="text-text-muted" />
                  {p.kind === 'weighed' ? <span className="text-sm">{t('pos.perKilo')}</span> : null}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function CartPanel({ inclusive, onPay, onSend, sending }: { inclusive: boolean; onPay: () => void; onSend?: () => void; sending?: boolean }) {
  const { t } = useTranslation();
  const { lines, change, remove, setWeighing } = useCart();
  // M12.a: the running automatic promotions are applied to each line by themselves.
  const priced = pricedCart(lines, useLivePromotions().data?.items ?? [], new Date(), inclusive);
  const totals = computeTotals(priced.map((p) => p.line), inclusive);
  return (
    <section aria-label={t('pos.cart')} className="flex h-full flex-col gap-3 rounded-card border border-border bg-surface p-4">
      <h2 className="text-lg font-semibold text-text">{t('pos.cart')}</h2>
      {lines.length === 0 ? (
        <p className="flex-1 py-8 text-center text-text-muted">{t('pos.emptyCart')}</p>
      ) : (
        <ul className="flex flex-1 flex-col divide-y divide-border overflow-y-auto">
          {lines.map(({ product, qtyMilli }, i) => (
            <li key={product.id} className="flex items-center gap-2 py-2">
              <div className="min-w-0 flex-1">
                <p className="wrap-break-word text-base text-text">{product.name}</p>
                <Money halalas={Math.round((product.price * qtyMilli) / 1000)} className="text-sm text-text-muted" />
                {priced[i]?.promotion ? (
                  <p className="flex flex-wrap items-baseline gap-x-1 text-sm text-success">
                    <span className="wrap-break-word">{t('pos.promotionLine', { name: priced[i].promotion.name })}</span>
                    <Money halalas={priced[i].saved} />
                  </p>
                ) : null}
              </div>
              {product.kind === 'weighed' ? (
                <button type="button" onClick={() => setWeighing(product)} aria-label={t('pos.editWeight', { name: product.name })}
                  className="tabular min-h-11 rounded-button border border-border px-3 text-text hover:border-primary">
                  {t('pos.kilos', { kg: formatKilos(qtyMilli) })}
                </button>
              ) : (
                <>
                  <IconButton label={t('pos.decrease', { name: product.name })} icon={<Minus aria-hidden className="size-4" />} onClick={() => change(product.id, -1000)} />
                  <span className="tabular w-8 text-center" aria-label={t('pos.qty', { qty: qtyMilli / 1000 })}>{qtyMilli / 1000}</span>
                  <IconButton label={t('pos.increase', { name: product.name })} icon={<Plus aria-hidden className="size-4" />} onClick={() => change(product.id, 1000)} />
                </>
              )}
              <IconButton label={t('pos.remove', { name: product.name })} icon={<Trash aria-hidden className="size-4" />} onClick={() => remove(product.id)} />
            </li>
          ))}
        </ul>
      )}
      <dl className="flex flex-col gap-1 border-t border-border pt-3 text-sm">
        <div className="flex justify-between"><dt className="text-text-muted">{t('pos.subtotal')}</dt><dd><Money halalas={totals.net} /></dd></div>
        <div className="flex justify-between"><dt className="text-text-muted">{t('pos.vat')}</dt><dd><Money halalas={totals.vat} /></dd></div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 pt-1">
          <dt className="text-base font-semibold text-text">{t('pos.total')}</dt>
          <dd className="font-display text-4xl text-text"><Money halalas={totals.gross} /></dd>
        </div>
      </dl>
      {onSend ? (
        // M10.1: on a table the order goes to the kitchen; it is paid later from the table.
        <Button size="pos" disabled={lines.length === 0} loading={sending} onClick={onSend}>{t('tables.send')}</Button>
      ) : (
        <Button size="pos" disabled={lines.length === 0} onClick={onPay}>{t('pos.pay')}</Button>
      )}
    </section>
  );
}

export function PosPage() {
  const { t } = useTranslation();
  const catalog = useCatalog();
  const shift = useCurrentShift();
  const refresh = useRefreshPos();
  const lines = useCart((s) => s.lines);
  const payFor = useCart((s) => s.payFor);
  const setPayFor = useCart((s) => s.setPayFor);
  const location = useLocation();
  const navigate = useNavigate();
  // M9.2: «دفع» on a board item opens the cashier for it; the link's state is read once.
  const incoming = (location.state as { payFor?: PayFor } | null)?.payFor;
  useEffect(() => {
    if (!incoming) return;
    setPayFor(incoming);
    navigate(location.pathname, { replace: true, state: null });
  }, [incoming, setPayFor, navigate, location.pathname]);
  const [mode, setMode] = useState<'sell' | 'pay' | 'receipt' | 'queued'>('sell');
  const [queued, setQueued] = useState<{ name: string; qtyMilli: number; price: number }[]>([]);
  const tenantId = useSession((st) => st.me?.tenant.id ?? '');
  const [sale, setSale] = useState<Sale | null>(null);
  // M10.1: «/pos?table=…» takes the order for a table (sent to the kitchen, paid later).
  const [params] = useSearchParams();
  const tableId = params.get('table');
  const tables = useTables(!!tableId);
  const table = tables.data?.items.find((x) => x.id === tableId) ?? null;
  const ticket = useTicket(table?.ticket_id ?? null);
  const refreshTables = useRefreshTables();
  const resetCart = useCart((s) => s.reset);
  const [tableNotice, setTableNotice] = useState('');
  const [tableError, setTableError] = useState('');
  const [sending, setSending] = useState(false);
  // M10.4: paying the table's order: choosing how (split), then the payment itself.
  const [splitting, setSplitting] = useState(false);
  const [ticketPay, setTicketPay] = useState<TicketPayment | null>(null);

  async function sendToKitchen() {
    if (!table || lines.length === 0) return;
    setSending(true);
    setTableError('');
    const items = lines.map((l) => ({ product_id: l.product.id, qty_milli: l.qtyMilli }));
    try {
      await (table.ticket_id
        ? api(`/tickets/${table.ticket_id}/items`, { method: 'POST', body: { items } })
        : api('/tickets', { method: 'POST', body: { table_id: table.id, items } }));
      resetCart();
      setCartOpen(false);
      setTableNotice(t('tables.sent'));
      await refreshTables();
    } catch (err) {
      setTableError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setSending(false);
    }
  }

  async function requestBill() {
    if (!table?.ticket_id) return;
    setSending(true);
    try {
      await api(`/tickets/${table.ticket_id}/bill`, { method: 'POST' });
      await refreshTables();
    } catch (err) {
      setTableError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setSending(false);
    }
  }
  const [cartOpen, setCartOpen] = useState(false);
  const posOn = moduleOn(useConfig().data?.config, 'pos'); // offline without config: stays on
  const inclusive = catalog.data?.prices_include_vat ?? true;
  const total = useMemo(
    () => computeTotals(lines.map((l) => ({ unitPrice: l.product.price, qtyMilli: l.qtyMilli, taxBp: l.product.tax_bp })), inclusive).gross,
    [lines, inclusive],
  );
  // M12.a: what the cart button shows, with the running promotions.
  const promos = useLivePromotions(posOn).data?.items;
  const promoted = computeTotals(pricedCart(lines, promos ?? [], new Date(), inclusive).map((p) => p.line), inclusive).gross;

  if (catalog.isPending || shift.isPending) {
    return <div className="p-6" aria-busy="true"><Skeleton className="h-10 w-1/3" /><Skeleton className="mt-4 h-60" /></div>;
  }
  if (!posOn) return <ModuleOff />;
  if (!shift.data?.shift) return <OpenShift onOpened={() => void refresh()} />;
  if (!catalog.data) return null;

  if (mode === 'queued') {
    const queuedTotal = queued.reduce((sum, l) => sum + Math.round((l.price * l.qtyMilli) / 1000), 0);
    return (
      <main className="mx-auto flex max-w-sm flex-col gap-4 p-4">
        <h1 className="text-2xl text-text">{t('offline.saved')}</h1>
        <Card className="receipt flex flex-col gap-2">
          <p className="text-sm text-warning">{t('offline.provisional')}</p>
          <ul className="flex flex-col gap-1">
            {queued.map((l, i) => (
              <li key={i} className="flex justify-between"><span>{`${l.name} × ${l.qtyMilli / 1000}`}</span><Money halalas={Math.round((l.price * l.qtyMilli) / 1000)} /></li>
            ))}
          </ul>
          <p className="flex justify-between border-t border-border pt-2 font-semibold"><span>{t('pos.total')}</span><Money halalas={queuedTotal} /></p>
        </Card>
        <Button size="pos" onClick={() => setMode('sell')}>{t('pos.newSale')}</Button>
      </main>
    );
  }

  if (mode === 'receipt' && sale) {
    return <Receipt sale={sale} onNewSale={() => { setSale(null); setMode('sell'); }} />;
  }

  return (
    <main className="flex flex-col gap-4 p-4 pb-24 lg:pb-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl text-text wrap-break-word">{table ? table.name : t('pos.title')}</h1>
        <div className="flex flex-wrap items-center gap-3">
          {tenantId ? <ConnectionStatus tenantId={tenantId} /> : null}
          {table ? <Link to="/tables" className="text-sm text-primary underline">{t('tables.back')}</Link> : null}
          <Link to="/pos/close" className="text-sm text-primary underline">{t('pos.closeShift')}</Link>
        </div>
      </div>
      {table ? (
        <>
          <p role="status" className={tableNotice ? 'text-text' : 'sr-only'}>{tableNotice}</p>
          {tableError ? <p role="alert" className="text-sm text-danger">{tableError}</p> : null}
          {ticket.data && !splitting && !ticketPay ? (
            <TicketPanel ticket={ticket.data} busy={sending} onBill={() => void requestBill()}
              onPay={() => { setTableNotice(''); setSplitting(true); }} />
          ) : null}
          {ticket.data && splitting ? (
            <TicketPay ticket={ticket.data} onCancel={() => setSplitting(false)}
              onContinue={(payment) => { setSplitting(false); setTicketPay(payment); }} />
          ) : null}
          {ticket.data && ticketPay ? (
            <div className="max-w-xl">
              <PaymentPanel
                total={ticketPay.total}
                ticket={{ id: ticket.data.id, ...(ticketPay.itemIds ? { itemIds: ticketPay.itemIds } : {}), ...(ticketPay.shares ? { shares: ticketPay.shares } : {}) }}
                onCancel={() => setTicketPay(null)}
                onQueued={(queuedLines) => { setTicketPay(null); setQueued(queuedLines); setMode('queued'); }}
                onPaid={(s) => { setTicketPay(null); setSale(s); setMode('receipt'); void refresh(); void refreshTables(); }}
              />
            </div>
          ) : null}
        </>
      ) : null}
      {payFor ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-primary-tint p-3">
          <p className="font-medium text-text wrap-break-word">
            {payFor.part === 'deposit' || payFor.part === 'remaining'
              ? t(`pos.payForPart.${payFor.part}`, { title: payFor.title })
              : t('pos.payFor', { title: payFor.title })}
          </p>
          <Button variant="secondary" onClick={() => setPayFor(null)}>{t('pos.payForClear')}</Button>
        </div>
      ) : null}
      {payFor?.amount !== undefined && (payFor.part === 'deposit' || payFor.part === 'remaining') ? (
        // M9.3: the amount comes from the order; no products to pick.
        <div className="max-w-xl">
          <PaymentPanel
            total={payFor.amount}
            onCancel={() => setPayFor(null)}
            onQueued={(lines) => { setQueued(lines); setMode('queued'); }}
            onPaid={(s) => { setSale(s); setMode('receipt'); void refresh(); }}
          />
        </div>
      ) : (
      <div className="grid gap-4 lg:grid-cols-[62fr_38fr]">
        <WeightDialog />
        <ProductGrid catalog={catalog.data} />
        <div className={`${cartOpen ? 'fixed inset-0 z-40 overflow-y-auto bg-bg p-4' : 'hidden'} lg:static lg:block lg:p-0`}>
          {mode === 'pay' ? (
            <PaymentPanel
              total={total}
              inclusive={inclusive}
              onCancel={() => setMode('sell')}
              onQueued={(lines) => {
                setQueued(lines);
                setMode('queued');
                setCartOpen(false);
              }}
              onPaid={(s) => {
                setSale(s);
                setMode('receipt');
                setCartOpen(false);
                void refresh();
              }}
            />
          ) : (
            <CartPanel inclusive={inclusive} onPay={() => setMode('pay')} sending={sending}
              {...(table ? { onSend: () => void sendToKitchen() } : {})} />
          )}
          {cartOpen ? (
            <Button variant="ghost" className="mt-3 w-full lg:hidden" onClick={() => setCartOpen(false)}>{t('actions.close')}</Button>
          ) : null}
        </div>
      </div>
      )}
      {/* Phone: fixed cart bar (PRD 13.2). The summary opens the cart; «دفع» goes straight to
          payment so a one-product sale stays at three taps on phones too (PRD 1.4). */}
      {lines.length > 0 && !cartOpen ? (
        <div className="fixed inset-x-4 bottom-4 z-10 flex min-h-14 max-md:bottom-18 items-stretch overflow-hidden rounded-button bg-primary text-on-primary shadow-2 [&_span]:text-on-primary lg:hidden">
          <button type="button" onClick={() => setCartOpen(true)}
            aria-label={t('pos.openCart', { items: t('pos.items', { count: lines.length }) })}
            className="flex flex-1 items-center justify-between gap-3 px-4">
            <span>{t('pos.items', { count: lines.length })}</span>
            <Money halalas={promoted} className="text-on-primary" />
          </button>
          <button type="button" onClick={() => (table ? void sendToKitchen() : (setMode('pay'), setCartOpen(true)))}
            className="border-s border-on-primary/30 px-6 text-lg font-semibold">
            {table ? t('tables.send') : t('pos.pay')}
          </button>
        </div>
      ) : null}
    </main>
  );
}
