import { Minus, Plus, ShoppingBag, Trash } from '@phosphor-icons/react';
import { Button, Card, Chip, Dialog, EmptyState, IconButton, Skeleton, TextField } from '@riwaq/ui';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router';
import tokens from '../../../../packages/brand/tokens.json';
import { formatClock } from '../branches/clock';
import { ApiError, api } from '../lib/api';
import { brandForWhiteText } from '../lib/contrast';
import { normalizeDigits } from '../lib/digits';
import { computeTotals } from '../pos/money';
import { pricedCart } from '../pos/promotions';
import { matches } from '../pos/search';
import { usePublicStorefront, useTableBill, type OnlineOrder, type PublicProduct } from './api';
import { formatPublicNumber, formatPublicPrice } from './format';

const ON_BRAND = tokens.light['on-primary'];

export interface PublicCartLine {
  product: PublicProduct;
  qty: number;
  note: string;
}

/** M13.2 (PRD 13.7): customer-facing public menu at /s/:slug (optionally bound to ?table=id). */
export function PublicMenuPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { slug = '' } = useParams();
  const [searchParams] = useSearchParams();
  const tableId = searchParams.get('table');
  const query = usePublicStorefront(slug, tableId);
  const billQuery = useTableBill(slug, tableId);

  const [search, setSearch] = useState('');
  const [categoryId, setCategoryId] = useState<string>('all');
  const [selected, setSelected] = useState<PublicProduct | null>(null);
  const [draftQty, setDraftQty] = useState(1);
  const [draftNote, setDraftNote] = useState('');
  const [cart, setCart] = useState<PublicCartLine[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [fulfillment, setFulfillment] = useState<'pickup' | 'table' | 'delivery' | 'curbside'>('pickup');
  const [zoneId, setZoneId] = useState('');
  const [deliveryAddress, setDeliveryAddress] = useState('');
  const [carPlate, setCarPlate] = useState('');
  const [carColor, setCarColor] = useState('');
  const [customerName, setCustomerName] = useState('');
  const [customerPhone, setCustomerPhone] = useState('');
  const [orderNote, setOrderNote] = useState('');
  const [orderError, setOrderError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const data = query.data;
  const eastern = data?.shop.eastern_digits ?? false;
  const inclusive = data?.shop.prices_include_vat ?? true;

  useEffect(() => {
    if (!slug) return;
    const link = document.createElement('link');
    link.rel = 'manifest';
    link.href = `/api/v1/public/s/${encodeURIComponent(slug)}/manifest.webmanifest`;
    document.head.appendChild(link);
    return () => {
      link.remove();
    };
  }, [slug]);

  const filteredProducts = useMemo(() => {
    if (!data) return [];
    return data.products.filter((p) => {
      if (categoryId !== 'all' && p.category_id !== categoryId) return false;
      return matches(p.name, search);
    });
  }, [data, categoryId, search]);

  const priced = useMemo(() => {
    if (!data) return [];
    return pricedCart(
      cart.map((c) => ({ product: c.product, qtyMilli: c.qty * 1000 })),
      data.promotions,
      new Date(),
      inclusive,
    );
  }, [cart, data, inclusive]);

  const totals = useMemo(() => {
    if (priced.length === 0) return { gross: 0 };
    return computeTotals(priced.map((p) => p.line), inclusive);
  }, [priced, inclusive]);

  const totalItems = cart.reduce((sum, line) => sum + line.qty, 0);

  function openProduct(product: PublicProduct) {
    setSelected(product);
    setDraftQty(1);
    setDraftNote('');
  }

  function addToCart(product: PublicProduct, qty: number, note: string) {
    const cleanNote = note.trim();
    setCart((prev) => {
      const idx = prev.findIndex((l) => l.product.id === product.id && l.note === cleanNote);
      if (idx === -1) return [...prev, { product, qty, note: cleanNote }];
      return prev.map((l, i) => (i === idx ? { ...l, qty: l.qty + qty } : l));
    });
    setSelected(null);
  }

  function updateQty(index: number, delta: number) {
    setCart((prev) =>
      prev
        .map((l, i) => (i === index ? { ...l, qty: l.qty + delta } : l))
        .filter((l) => l.qty > 0),
    );
  }

  async function submitOrder(): Promise<boolean> {
    if (cart.length === 0 || submitting) return false;
    setOrderError('');
    if (!customerName.trim()) {
      setOrderError(t('publicMenu.nameRequired'));
      return false;
    }
    const phone = normalizeDigits(customerPhone);
    if (!/^05\d{8}$/.test(phone)) {
      setOrderError(t('publicMenu.phoneError'));
      return false;
    }
    const zones = data?.delivery_zones ?? [];
    const chosenMode = !data?.table && fulfillment === 'table' ? 'pickup' : fulfillment;
    const chosenZoneId = chosenMode === 'delivery' ? (zoneId || zones[0]?.id || '') : null;
    if (chosenMode === 'delivery' && (!chosenZoneId || deliveryAddress.trim().length < 3)) {
      setOrderError(t('errors.required'));
      return false;
    }
    if (chosenMode === 'curbside' && (!carPlate.trim() || !carColor.trim())) {
      setOrderError(t('errors.required'));
      return false;
    }
    setSubmitting(true);
    try {
      const order = await api<OnlineOrder>(`/storefront/public/${encodeURIComponent(slug)}/orders`, {
        method: 'POST',
        body: {
          fulfillment: chosenMode,
          table_id: chosenMode === 'table' ? data?.table?.id : null,
          delivery_zone_id: chosenZoneId,
          delivery_address: chosenMode === 'delivery' ? deliveryAddress.trim() : '',
          car_plate: chosenMode === 'curbside' ? carPlate.trim() : '',
          car_color: chosenMode === 'curbside' ? carColor.trim() : '',
          customer_name: customerName.trim(),
          customer_phone: phone,
          note: orderNote.trim(),
          idempotency_key: crypto.randomUUID(),
          items: cart.map((c) => ({ product_id: c.product.id, qty: c.qty, note: c.note })),
        },
      });
      setCart([]);
      setCartOpen(false);
      navigate(`/s/${slug}/orders/${order.order_number}`);
      return true;
    } catch (err) {
      setOrderError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    } finally {
      setSubmitting(false);
    }
  }

  if (query.isLoading) {
    return (
      <main className="mx-auto flex max-w-4xl flex-col gap-4 p-4" aria-busy="true">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-48 w-full" />
      </main>
    );
  }

  if (query.isError || !data) {
    const notFound = query.error instanceof ApiError && query.error.status === 404;
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-6">
        <Card className="flex flex-col gap-3">
          <h1 className="text-2xl font-semibold text-text">
            {notFound ? t('publicMenu.notFoundTitle') : t('views.loadError')}
          </h1>
          <p className="text-text-muted">
            {notFound ? t('publicMenu.notFoundText') : t('errors.network')}
          </p>
          {!notFound ? (
            <div>
              <Button variant="secondary" onClick={() => void query.refetch()}>{t('views.retry')}</Button>
            </div>
          ) : null}
        </Card>
      </main>
    );
  }

  const { shop, categories, table } = data;
  const brand = brandForWhiteText(shop.brand_color);
  const marks = { am: t('branches.am'), pm: t('branches.pm') };

  return (
    <div className="min-h-screen bg-bg pb-24 text-text">
      <header className="px-4 py-6" style={{ backgroundColor: brand.color, color: ON_BRAND }}>
        <div className="mx-auto flex max-w-4xl flex-col gap-3">
          <div className="flex flex-wrap items-center gap-3">
            {shop.logo_url ? (
              <img
                src={shop.logo_url}
                alt={shop.name}
                loading="lazy"
                className="size-14 rounded-card bg-surface object-contain p-1"
              />
            ) : null}
            <div className="min-w-0 flex-1">
              <h1 className="font-display text-2xl font-semibold wrap-break-word">{shop.name}</h1>
              <p className="text-sm opacity-90">{shop.business_type_name}</p>
            </div>
            <Chip tone={shop.accepting_orders ? 'success' : 'warning'}>
              {shop.prayer_paused
                ? t('storefrontExtra.prayerPausedBanner', {
                    prayer: shop.pause_reason ?? '',
                    reopens: shop.reopens_at ?? '',
                  })
                : shop.accepting_orders
                  ? t('publicMenu.openNow')
                  : shop.open_now
                    ? t('publicMenu.cutoffNotice')
                    : t('publicMenu.closedNow')}
            </Chip>
            {shop.ramadan_mode_enabled ? (
              <Chip tone="primary">{t('storefrontExtra.ramadanBadge')}</Chip>
            ) : null}
          </div>
          {shop.welcome_note ? (
            <p className="text-sm opacity-95 wrap-break-word">{shop.welcome_note}</p>
          ) : null}
          <div className="flex flex-wrap items-center gap-2 text-xs opacity-90">
            {shop.opens && shop.closes ? (
              <span>
                {t('publicMenu.hours', {
                  opens: formatClock(shop.opens, marks),
                  closes: formatClock(shop.closes, marks),
                })}
              </span>
            ) : null}
            {table ? (
              <span className="rounded-chip bg-surface px-3 py-1 font-medium text-text">
                {table.name}
              </span>
            ) : null}
            <Link
              to={`/s/${slug}/book`}
              className="rounded-chip border border-current px-3 py-1 text-xs font-medium"
            >
              {t('bookings.link')}
            </Link>
            <Link
              to={`/s/${slug}/account`}
              className="rounded-chip border border-current px-3 py-1 text-xs font-medium"
            >
              {t('customerAccount.link')}
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-4xl flex-col gap-4 p-4">
        {table && billQuery.data?.has_open_bill ? (
          <Card className="flex flex-wrap items-center justify-between gap-3 border-primary bg-primary-tint">
            <span className="font-medium text-text">{t('payAtTable.banner')}</span>
            <Link
              to={`/s/${slug}/table/${table.id}/pay`}
              className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 py-2 text-sm font-semibold text-on-primary"
            >
              {t('payAtTable.openBill')}
            </Link>
          </Card>
        ) : null}
        <TextField
          label={t('publicMenu.search')}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />

        {categories.length > 0 ? (
          <div className="flex flex-wrap gap-2" role="region" aria-label={t('publicMenu.allCategories')}>
            <button
              type="button"
              onClick={() => setCategoryId('all')}
              className={`min-h-11 rounded-chip border px-4 py-2 text-sm font-medium ${
                categoryId === 'all'
                  ? 'border-primary bg-primary-tint text-primary'
                  : 'border-border bg-surface text-text hover:bg-surface-2'
              }`}
            >
              {t('publicMenu.allCategories')}
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoryId(cat.id)}
                className={`min-h-11 rounded-chip border px-4 py-2 text-sm font-medium wrap-break-word ${
                  categoryId === cat.id
                    ? 'border-primary bg-primary-tint text-primary'
                    : 'border-border bg-surface text-text hover:bg-surface-2'
                }`}
              >
                {cat.name}
              </button>
            ))}
          </div>
        ) : null}

        {filteredProducts.length === 0 ? (
          <EmptyState
            text={data.products.length === 0 ? t('publicMenu.emptyCatalog') : t('publicMenu.noResults')}
          />
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {filteredProducts.map((product) => (
              <li key={product.id}>
                <Card className="flex h-full flex-col justify-between gap-3">
                  <div className="flex gap-3">
                    {product.image_url ? (
                      <img
                        src={product.image_url}
                        alt={product.name}
                        loading="lazy"
                        decoding="async"
                        className="size-20 shrink-0 rounded-card border border-border object-cover"
                      />
                    ) : null}
                    <div className="flex min-w-0 flex-1 flex-col gap-1">
                      <h2 className="text-base font-semibold text-text wrap-break-word">{product.name}</h2>
                      {product.details.map((d) => (
                        <p key={d.key} className="text-xs text-text-muted wrap-break-word">
                          {d.label}: {d.value}
                        </p>
                      ))}
                      <p className="text-base font-semibold text-primary">
                        <span dir="ltr" className="tabular-nums">
                          {formatPublicPrice(product.price, eastern)}
                        </span>{' '}
                        <span>{t('publicMenu.currency')}</span>
                      </p>
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <Button
                      variant="secondary"
                      aria-label={t('publicMenu.addAria', { name: product.name })}
                      disabled={!shop.accepting_orders}
                      onClick={() => openProduct(product)}
                    >
                      {t('publicMenu.add')}
                    </Button>
                  </div>
                </Card>
              </li>
            ))}
          </ul>
        )}
      </main>

      {selected ? (
        <Dialog
          open={Boolean(selected)}
          onOpenChange={(open) => { if (!open) setSelected(null); }}
          title={selected.name}
          confirmLabel={t('publicMenu.addToCart')}
          cancelLabel={t('publicMenu.close')}
          onConfirm={() => {
            addToCart(selected, draftQty, draftNote);
            return true;
          }}
        >
          <div className="flex flex-col gap-3">
            {selected.image_url ? (
              <img
                src={selected.image_url}
                alt={selected.name}
                className="max-h-48 w-full rounded-card border border-border object-cover"
              />
            ) : null}
            <p className="text-lg font-semibold text-primary">
              <span dir="ltr" className="tabular-nums">
                {formatPublicPrice(selected.price, eastern)}
              </span>{' '}
              <span>{t('publicMenu.currency')}</span>
            </p>
            {selected.details.map((d) => (
              <p key={d.key} className="text-sm text-text-muted wrap-break-word">
                {d.label}: {d.value}
              </p>
            ))}
            <div className="flex items-center justify-between gap-3">
              <span className="text-sm font-medium text-text">{t('publicMenu.qty')}</span>
              <div className="flex items-center gap-2">
                <IconButton
                  label={t('publicMenu.decrease')}
                  icon={<Minus aria-hidden className="size-4" />}
                  onClick={() => setDraftQty((q) => Math.max(1, q - 1))}
                />
                <span className="min-w-8 text-center text-base font-semibold tabular-nums">
                  {formatPublicNumber(draftQty, eastern)}
                </span>
                <IconButton
                  label={t('publicMenu.increase')}
                  icon={<Plus aria-hidden className="size-4" />}
                  onClick={() => setDraftQty((q) => Math.min(50, q + 1))}
                />
              </div>
            </div>
            <TextField
              label={t('publicMenu.itemNote')}
              hint={t('publicMenu.itemNoteHint')}
              maxLength={120}
              value={draftNote}
              onChange={(e) => setDraftNote(e.target.value)}
            />
          </div>
        </Dialog>
      ) : null}

      {totalItems > 0 ? (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface p-3 shadow-raised">
          <div className="mx-auto flex max-w-4xl items-center justify-between gap-3">
            <div className="flex flex-col">
              <span className="text-sm text-text-muted">{t('publicMenu.total')}</span>
              <span className="font-display text-xl font-semibold text-text">
                <span dir="ltr" className="tabular-nums">
                  {formatPublicPrice(totals.gross, eastern)}
                </span>{' '}
                <span>{t('publicMenu.currency')}</span>
              </span>
            </div>
            <Button onClick={() => setCartOpen(true)}>
              <ShoppingBag aria-hidden className="size-5" />
              {t('publicMenu.viewCart', { count: totalItems })}
            </Button>
          </div>
        </div>
      ) : null}

      <Dialog
        open={cartOpen}
        onOpenChange={(open) => {
          setCartOpen(open);
          if (open && table) setFulfillment('table');
          if (!open) setOrderError('');
        }}
        title={t('publicMenu.cartTitle')}
        confirmLabel={cart.length > 0 ? t('publicMenu.submitOrder') : t('publicMenu.close')}
        cancelLabel={t('publicMenu.close')}
        onConfirm={() => (cart.length > 0 ? submitOrder() : true)}
      >
        {cart.length === 0 ? (
          <p className="text-text-muted">{t('publicMenu.emptyCart')}</p>
        ) : (
          <div className="flex flex-col gap-3">
            <ul className="flex flex-col gap-2">
              {cart.map((line, i) => (
                <li key={`${line.product.id}-${i}`} className="flex items-start justify-between gap-2 border-b border-border pb-2">
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="font-medium text-text wrap-break-word">{line.product.name}</span>
                    {line.note ? <span className="text-xs text-text-muted wrap-break-word">{line.note}</span> : null}
                    <span className="text-sm text-primary">
                      <span dir="ltr" className="tabular-nums">
                        {formatPublicPrice(line.product.price * line.qty, eastern)}
                      </span>{' '}
                      <span>{t('publicMenu.currency')}</span>
                    </span>
                  </div>
                  <div className="flex items-center gap-1">
                    <IconButton
                      label={t('publicMenu.decrease')}
                      icon={<Minus aria-hidden className="size-4" />}
                      onClick={() => updateQty(i, -1)}
                    />
                    <span className="min-w-6 text-center text-sm font-semibold tabular-nums">
                      {formatPublicNumber(line.qty, eastern)}
                    </span>
                    <IconButton
                      label={t('publicMenu.increase')}
                      icon={<Plus aria-hidden className="size-4" />}
                      onClick={() => updateQty(i, 1)}
                    />
                    <IconButton
                      label={t('publicMenu.remove')}
                      icon={<Trash aria-hidden className="size-4" />}
                      onClick={() => updateQty(i, -line.qty)}
                    />
                  </div>
                </li>
              ))}
            </ul>
            <div className="flex items-center justify-between pt-2 text-base font-semibold text-text">
              <span>{t('publicMenu.total')}</span>
              <span>
                <span dir="ltr" className="tabular-nums">
                  {formatPublicPrice(totals.gross, eastern)}
                </span>{' '}
                <span>{t('publicMenu.currency')}</span>
              </span>
            </div>
            {(table || (data.delivery_zones ?? []).length > 0 || shop.curbside_enabled) ? (
              <fieldset className="flex flex-col gap-2 pt-1">
                <legend className="text-sm font-medium text-text">{t('publicMenu.fulfillment')}</legend>
                {table ? (
                  <label className="inline-flex min-h-11 items-center gap-2 text-sm text-text">
                    <input
                      type="radio"
                      name="fulfillment"
                      checked={fulfillment === 'table'}
                      onChange={() => setFulfillment('table')}
                      className="size-4 accent-primary"
                    />
                    {t('publicMenu.atTable', { name: table.name })}
                  </label>
                ) : null}
                <label className="inline-flex min-h-11 items-center gap-2 text-sm text-text">
                  <input
                    type="radio"
                    name="fulfillment"
                    checked={fulfillment === 'pickup'}
                    onChange={() => setFulfillment('pickup')}
                    className="size-4 accent-primary"
                  />
                  {t('publicMenu.pickup')}
                </label>
                {(data.delivery_zones ?? []).length > 0 ? (
                  <label className="inline-flex min-h-11 items-center gap-2 text-sm text-text">
                    <input
                      type="radio"
                      name="fulfillment"
                      checked={fulfillment === 'delivery'}
                      onChange={() => setFulfillment('delivery')}
                      className="size-4 accent-primary"
                    />
                    {t('storefrontExtra.delivery')}
                  </label>
                ) : null}
                {shop.curbside_enabled ? (
                  <label className="inline-flex min-h-11 items-center gap-2 text-sm text-text">
                    <input
                      type="radio"
                      name="fulfillment"
                      checked={fulfillment === 'curbside'}
                      onChange={() => setFulfillment('curbside')}
                      className="size-4 accent-primary"
                    />
                    {t('storefrontExtra.curbside')}
                  </label>
                ) : null}
              </fieldset>
            ) : null}
            {fulfillment === 'delivery' && (data.delivery_zones ?? []).length > 0 ? (
              <>
                <label className="flex flex-col gap-1 text-sm text-text">
                  {t('storefrontExtra.deliveryZone')}
                  <select
                    value={zoneId || data.delivery_zones![0]!.id}
                    onChange={(e) => setZoneId(e.target.value)}
                    className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text"
                  >
                    {(data.delivery_zones ?? []).map((z) => (
                      <option key={z.id} value={z.id}>
                        {z.name} ({formatPublicPrice(z.fee_halalas, eastern)} {t('publicMenu.currency')})
                      </option>
                    ))}
                  </select>
                </label>
                <TextField
                  label={t('storefrontExtra.deliveryAddress')}
                  maxLength={300}
                  value={deliveryAddress}
                  onChange={(e) => { setDeliveryAddress(e.target.value); setOrderError(''); }}
                />
              </>
            ) : null}
            {fulfillment === 'curbside' && shop.curbside_enabled ? (
              <div className="grid gap-3 sm:grid-cols-2">
                <TextField
                  label={t('storefrontExtra.carPlate')}
                  maxLength={30}
                  value={carPlate}
                  onChange={(e) => { setCarPlate(e.target.value); setOrderError(''); }}
                />
                <TextField
                  label={t('storefrontExtra.carColor')}
                  maxLength={30}
                  value={carColor}
                  onChange={(e) => { setCarColor(e.target.value); setOrderError(''); }}
                />
              </div>
            ) : null}
            <TextField
              label={t('publicMenu.customerName')}
              maxLength={120}
              value={customerName}
              onChange={(e) => { setCustomerName(e.target.value); setOrderError(''); }}
            />
            <TextField
              label={t('publicMenu.customerPhone')}
              hint={t('auth.phoneHint')}
              inputMode="tel"
              dir="ltr"
              value={customerPhone}
              onChange={(e) => { setCustomerPhone(e.target.value); setOrderError(''); }}
            />
            <TextField
              label={t('publicMenu.orderNote')}
              maxLength={240}
              value={orderNote}
              onChange={(e) => setOrderNote(e.target.value)}
            />
            <p className="text-xs text-text-muted">{t('publicMenu.payOnReceipt')}</p>
            {orderError ? <p role="alert" className="text-sm text-danger">{orderError}</p> : null}
          </div>
        )}
      </Dialog>
    </div>
  );
}
