import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { MarketingLayout } from './MarketingLayout';
import { qrSvgMarkup } from './qrSvg';

const TOOL_KEYS = [
  'vat',
  'menuQr',
  'recipeCost',
  'whatsappQr',
  'paymentFees',
  'breakEven',
  'simpleInvoice',
  'margin',
  'shopNames',
] as const;

type ToolKey = (typeof TOOL_KEYS)[number];

const FEE_METHODS = ['mada', 'visa', 'applePay'] as const;
type FeeMethod = (typeof FEE_METHODS)[number];

const DEFAULT_RATES: Record<FeeMethod, { pct: string; fixed: string }> = {
  mada: { pct: '1.75', fixed: '1.00' },
  visa: { pct: '2.50', fixed: '1.00' },
  applePay: { pct: '2.20', fixed: '1.00' },
};

const NAME_CATEGORIES = ['cafe', 'restaurant', 'bakery', 'salon', 'shop'] as const;
type NameCategory = (typeof NAME_CATEGORIES)[number];

const NAME_POOLS: Record<NameCategory, { prefixes: string[]; nouns: string[] }> = {
  cafe: {
    prefixes: ['الديوان', 'رِواق', 'محمصة', 'ركن', 'نسيم', 'فنجان'],
    nouns: ['القهوة', 'نجد', 'الحجاز', 'الصباح', 'الأصيل', 'الواحة'],
  },
  restaurant: {
    prefixes: ['سفرة', 'مذاق', 'دار', 'ليوان', 'أطياف', 'مائدة'],
    nouns: ['الضيافة', 'الأصالة', 'الرياض', 'البلد', 'الكرم', 'التنور'],
  },
  bakery: {
    prefixes: ['فرن', 'سنبلة', 'حلا', 'مخبز', 'زبدة', 'عجين'],
    nouns: ['الصباح', 'القمح', 'الذهب', 'التمر', 'الهيل', 'الدار'],
  },
  salon: {
    prefixes: ['لمسة', 'أناة', 'زينة', 'مرآة', 'إطلالة', 'رقي'],
    nouns: ['العناية', 'الجمال', 'الأناقة', 'الحرير', 'الندى', 'الورود'],
  },
  shop: {
    prefixes: ['بيت', 'متجر', 'اختيار', 'ركن', 'وجهة', 'مقتنيات'],
    nouns: ['الجودة', 'الذوق', 'النخبة', 'الدار', 'اليوم', 'الوفرة'],
  },
};

function toNum(v: string): number {
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? n : 0;
}

function fmt(n: number): string {
  return (Number.isFinite(n) ? n : 0).toFixed(2);
}

function normalizeSaudiWa(phone: string): string {
  const digits = phone.replace(/\D/g, '');
  if (digits.startsWith('05') && digits.length === 10) return `966${digits.slice(1)}`;
  if (digits.startsWith('5') && digits.length === 9) return `966${digits}`;
  return digits || '966500000000';
}

export function ToolsPage() {
  const { t } = useTranslation();
  const [active, setActive] = useState<ToolKey>('vat');

  // 1. VAT
  const [vatMode, setVatMode] = useState<'add' | 'extract'>('add');
  const [vatAmount, setVatAmount] = useState('100');

  // 2. Menu QR
  const [menuUrl, setMenuUrl] = useState('https://riwaq.sa/s/al-diwan');

  // 3. Recipe Cost
  const [itemName, setItemName] = useState('');
  const [ingredientsCost, setIngredientsCost] = useState('12');
  const [packagingCost, setPackagingCost] = useState('2');
  const [targetMargin, setTargetMargin] = useState('65');

  // 4. WhatsApp QR
  const [waPhone, setWaPhone] = useState('0501234567');
  const [waMsg, setWaMsg] = useState(() => t('freeTools.whatsapp.defaultMessage'));
  const [waCopied, setWaCopied] = useState(false);

  // 5. Payment Fees
  const [feeMethod, setFeeMethod] = useState<FeeMethod>('mada');
  const [feeAmount, setFeeAmount] = useState('100');
  const [feePct, setFeePct] = useState(DEFAULT_RATES.mada.pct);
  const [feeFixed, setFeeFixed] = useState(DEFAULT_RATES.mada.fixed);

  // 6. Break-Even
  const [fixedCosts, setFixedCosts] = useState('15000');
  const [bePrice, setBePrice] = useState('35');
  const [beVarCost, setBeVarCost] = useState('15');

  // 7. Simple Invoice
  const [invShop, setInvShop] = useState('');
  const [invCustomer, setInvCustomer] = useState('');
  const [invItem, setInvItem] = useState('');
  const [invQty, setInvQty] = useState('1');
  const [invUnit, setInvUnit] = useState('50');

  // 8. Margin
  const [mCost, setMCost] = useState('40');
  const [mPrice, setMPrice] = useState('65');

  // 9. Shop Names
  const [nameCat, setNameCat] = useState<NameCategory>('cafe');
  const [nameSeed, setNameSeed] = useState(0);

  // Calculations
  const vatVal = toNum(vatAmount);
  const vatNet = vatMode === 'add' ? vatVal : vatVal / 1.15;
  const vatTax = vatMode === 'add' ? vatVal * 0.15 : vatVal - vatNet;
  const vatGross = vatMode === 'add' ? vatVal * 1.15 : vatVal;

  const menuQrUri = useMemo(
    () => `data:image/svg+xml;utf8,${encodeURIComponent(qrSvgMarkup(menuUrl))}`,
    [menuUrl],
  );

  const recTotal = toNum(ingredientsCost) + toNum(packagingCost);
  const recMargin = Math.min(95, toNum(targetMargin));
  const recSuggested = recMargin < 100 ? recTotal / (1 - recMargin / 100) : recTotal;
  const recWithVat = recSuggested * 1.15;

  const waLink = `https://wa.me/${normalizeSaudiWa(waPhone)}?text=${encodeURIComponent(waMsg)}`;
  const waQrUri = useMemo(
    () => `data:image/svg+xml;utf8,${encodeURIComponent(qrSvgMarkup(waLink))}`,
    [waLink],
  );

  const fAmt = toNum(feeAmount);
  const totalFee = fAmt > 0 ? (fAmt * toNum(feePct)) / 100 + toNum(feeFixed) : 0;
  const netDeposit = Math.max(0, fAmt - totalFee);

  const beContrib = toNum(bePrice) - toNum(beVarCost);
  const beUnits = beContrib > 0 ? Math.ceil(toNum(fixedCosts) / beContrib) : 0;
  const beRevenue = beUnits * toNum(bePrice);

  const invTotal = toNum(invQty) * toNum(invUnit);

  const mCostNum = toNum(mCost);
  const mPriceNum = toNum(mPrice);
  const mProfit = mPriceNum - mCostNum;
  const mMarginPct = mPriceNum > 0 ? (mProfit / mPriceNum) * 100 : 0;
  const mMarkupPct = mCostNum > 0 ? (mProfit / mCostNum) * 100 : 0;

  const generatedNames = useMemo(() => {
    const pool = NAME_POOLS[nameCat];
    const items: string[] = [];
    for (let i = 0; i < 6; i += 1) {
      const p = pool.prefixes[(i + nameSeed) % pool.prefixes.length];
      const n = pool.nouns[(i * 2 + nameSeed) % pool.nouns.length];
      items.push(`${p} ${n}`);
    }
    return items;
  }, [nameCat, nameSeed]);

  function selectFeeMethod(method: FeeMethod) {
    setFeeMethod(method);
    setFeePct(DEFAULT_RATES[method].pct);
    setFeeFixed(DEFAULT_RATES[method].fixed);
  }

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-5xl px-4 py-12">
        <h1 className="font-display text-3xl font-semibold text-text">{t('freeTools.title')}</h1>
        <p className="mt-3 text-base text-text-muted">{t('freeTools.subtitle')}</p>

        <div
          role="tablist"
          aria-label={t('freeTools.tabsLabel')}
          className="mt-8 flex flex-wrap gap-2"
        >
          {TOOL_KEYS.map((key) => {
            const selected = active === key;
            return (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActive(key)}
                className={
                  selected
                    ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                    : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text hover:bg-surface-2'
                }
              >
                {t(`freeTools.tabs.${key}`)}
              </button>
            );
          })}
        </div>

        <div role="tabpanel" className="mt-6 rounded-card border border-border bg-surface p-6">
          {active === 'vat' ? (
            <div className="space-y-5">
              <div className="flex flex-wrap gap-2" role="group" aria-label={t('freeTools.vat.modeLabel')}>
                <button
                  type="button"
                  onClick={() => setVatMode('add')}
                  className={
                    vatMode === 'add'
                      ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                      : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm text-text'
                  }
                >
                  {t('freeTools.vat.add')}
                </button>
                <button
                  type="button"
                  onClick={() => setVatMode('extract')}
                  className={
                    vatMode === 'extract'
                      ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                      : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm text-text'
                  }
                >
                  {t('freeTools.vat.extract')}
                </button>
              </div>
              <div>
                <label htmlFor="vat-amount" className="block text-sm font-medium text-text">
                  {t('freeTools.vat.amount')}
                </label>
                <input
                  id="vat-amount"
                  type="number"
                  min="0"
                  step="0.01"
                  value={vatAmount}
                  onChange={(e) => setVatAmount(e.target.value)}
                  className="mt-1.5 min-h-11 w-full max-w-xs rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                />
              </div>
              <dl className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.vat.net')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(vatNet)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.vat.tax')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(vatTax)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.vat.gross')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-primary tabular-nums">
                    {fmt(vatGross)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}

          {active === 'menuQr' ? (
            <div className="grid gap-6 md:grid-cols-2 md:items-center">
              <div className="space-y-4">
                <label htmlFor="menu-qr-url" className="block text-sm font-medium text-text">
                  {t('freeTools.menuQr.url')}
                </label>
                <input
                  id="menu-qr-url"
                  type="url"
                  value={menuUrl}
                  onChange={(e) => setMenuUrl(e.target.value)}
                  className="min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                />
                <div className="flex flex-wrap gap-2">
                  <a
                    href={menuQrUri}
                    download="menu-qr.svg"
                    className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 text-sm font-semibold text-on-primary"
                  >
                    {t('freeTools.menuQr.download')}
                  </a>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text"
                  >
                    {t('freeTools.menuQr.print')}
                  </button>
                </div>
              </div>
              <div className="flex justify-center">
                <img
                  src={menuQrUri}
                  alt={t('freeTools.menuQr.alt')}
                  width={180}
                  height={180}
                  className="rounded-card border border-border bg-surface p-2"
                />
              </div>
            </div>
          ) : null}

          {active === 'recipeCost' ? (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="rec-name" className="block text-sm font-medium text-text">
                    {t('freeTools.recipe.itemName')}
                  </label>
                  <input
                    id="rec-name"
                    type="text"
                    value={itemName}
                    onChange={(e) => setItemName(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                  />
                </div>
                <div>
                  <label htmlFor="rec-ing" className="block text-sm font-medium text-text">
                    {t('freeTools.recipe.ingredientsCost')}
                  </label>
                  <input
                    id="rec-ing"
                    type="number"
                    min="0"
                    step="0.01"
                    value={ingredientsCost}
                    onChange={(e) => setIngredientsCost(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="rec-pack" className="block text-sm font-medium text-text">
                    {t('freeTools.recipe.packagingCost')}
                  </label>
                  <input
                    id="rec-pack"
                    type="number"
                    min="0"
                    step="0.01"
                    value={packagingCost}
                    onChange={(e) => setPackagingCost(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="rec-margin" className="block text-sm font-medium text-text">
                    {t('freeTools.recipe.targetMargin')}
                  </label>
                  <input
                    id="rec-margin"
                    type="number"
                    min="1"
                    max="95"
                    value={targetMargin}
                    onChange={(e) => setTargetMargin(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
              </div>
              <dl className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.recipe.totalCost')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(recTotal)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.recipe.suggestedPrice')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-primary tabular-nums">
                    {fmt(recSuggested)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.recipe.suggestedWithVat')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(recWithVat)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}

          {active === 'whatsappQr' ? (
            <div className="grid gap-6 md:grid-cols-2 md:items-center">
              <div className="space-y-4">
                <div>
                  <label htmlFor="wa-phone" className="block text-sm font-medium text-text">
                    {t('freeTools.whatsapp.phone')}
                  </label>
                  <input
                    id="wa-phone"
                    type="tel"
                    value={waPhone}
                    onChange={(e) => setWaPhone(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="wa-msg" className="block text-sm font-medium text-text">
                    {t('freeTools.whatsapp.message')}
                  </label>
                  <input
                    id="wa-msg"
                    type="text"
                    value={waMsg}
                    onChange={(e) => setWaMsg(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                  />
                </div>
                <div className="rounded-input border border-border bg-surface-2 p-3 text-xs text-text-muted break-all">
                  <span className="block font-medium text-text">{t('freeTools.whatsapp.linkLabel')}</span>
                  {waLink}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard?.writeText(waLink);
                    setWaCopied(true);
                    window.setTimeout(() => setWaCopied(false), 1500);
                  }}
                  className="min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary"
                >
                  {waCopied ? t('freeTools.whatsapp.copied') : t('freeTools.whatsapp.copy')}
                </button>
              </div>
              <div className="flex justify-center">
                <img
                  src={waQrUri}
                  alt={t('freeTools.whatsapp.alt')}
                  width={180}
                  height={180}
                  className="rounded-card border border-border bg-surface p-2"
                />
              </div>
            </div>
          ) : null}

          {active === 'paymentFees' ? (
            <div className="space-y-5">
              <div className="flex flex-wrap gap-2" role="group" aria-label={t('freeTools.fees.method')}>
                {FEE_METHODS.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => selectFeeMethod(m)}
                    className={
                      feeMethod === m
                        ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                        : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm text-text'
                    }
                  >
                    {t(`freeTools.fees.${m}`)}
                  </button>
                ))}
              </div>
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="fee-amt" className="block text-sm font-medium text-text">
                    {t('freeTools.fees.amount')}
                  </label>
                  <input
                    id="fee-amt"
                    type="number"
                    min="0"
                    step="0.01"
                    value={feeAmount}
                    onChange={(e) => setFeeAmount(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="fee-pct" className="block text-sm font-medium text-text">
                    {t('freeTools.fees.percentRate')}
                  </label>
                  <input
                    id="fee-pct"
                    type="number"
                    min="0"
                    step="0.01"
                    value={feePct}
                    onChange={(e) => setFeePct(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="fee-fixed" className="block text-sm font-medium text-text">
                    {t('freeTools.fees.fixedFee')}
                  </label>
                  <input
                    id="fee-fixed"
                    type="number"
                    min="0"
                    step="0.01"
                    value={feeFixed}
                    onChange={(e) => setFeeFixed(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
              </div>
              <dl className="grid gap-4 sm:grid-cols-2">
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.fees.totalFee')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-danger tabular-nums">
                    {fmt(totalFee)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.fees.netDeposit')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-primary tabular-nums">
                    {fmt(netDeposit)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}

          {active === 'breakEven' ? (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label htmlFor="be-fixed" className="block text-sm font-medium text-text">
                    {t('freeTools.breakEven.fixedCosts')}
                  </label>
                  <input
                    id="be-fixed"
                    type="number"
                    min="0"
                    step="1"
                    value={fixedCosts}
                    onChange={(e) => setFixedCosts(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="be-price" className="block text-sm font-medium text-text">
                    {t('freeTools.breakEven.unitPrice')}
                  </label>
                  <input
                    id="be-price"
                    type="number"
                    min="0"
                    step="0.01"
                    value={bePrice}
                    onChange={(e) => setBePrice(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="be-var" className="block text-sm font-medium text-text">
                    {t('freeTools.breakEven.unitCost')}
                  </label>
                  <input
                    id="be-var"
                    type="number"
                    min="0"
                    step="0.01"
                    value={beVarCost}
                    onChange={(e) => setBeVarCost(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
              </div>
              {beContrib <= 0 ? (
                <p className="text-sm text-danger">{t('freeTools.breakEven.invalidHint')}</p>
              ) : (
                <dl className="grid gap-4 sm:grid-cols-2">
                  <div className="rounded-card border border-border bg-surface-2 p-4">
                    <dt className="text-xs text-text-muted">{t('freeTools.breakEven.unitsNeeded')}</dt>
                    <dd className="mt-1 font-display text-xl font-semibold text-primary tabular-nums">
                      {beUnits}
                    </dd>
                  </div>
                  <div className="rounded-card border border-border bg-surface-2 p-4">
                    <dt className="text-xs text-text-muted">{t('freeTools.breakEven.revenueNeeded')}</dt>
                    <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                      {fmt(beRevenue)} <span className="text-xs">{t('freeTools.currency')}</span>
                    </dd>
                  </div>
                </dl>
              )}
            </div>
          ) : null}

          {active === 'simpleInvoice' ? (
            <div className="space-y-5">
              <p className="rounded-input border border-warning/40 bg-surface-2 px-4 py-3 text-sm text-warning">
                {t('freeTools.invoice.warning')}
              </p>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="inv-shop" className="block text-sm font-medium text-text">
                    {t('freeTools.invoice.shopName')}
                  </label>
                  <input
                    id="inv-shop"
                    type="text"
                    value={invShop}
                    onChange={(e) => setInvShop(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                  />
                </div>
                <div>
                  <label htmlFor="inv-cust" className="block text-sm font-medium text-text">
                    {t('freeTools.invoice.customerName')}
                  </label>
                  <input
                    id="inv-cust"
                    type="text"
                    value={invCustomer}
                    onChange={(e) => setInvCustomer(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                  />
                </div>
                <div>
                  <label htmlFor="inv-item" className="block text-sm font-medium text-text">
                    {t('freeTools.invoice.itemDesc')}
                  </label>
                  <input
                    id="inv-item"
                    type="text"
                    value={invItem}
                    onChange={(e) => setInvItem(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="inv-qty" className="block text-sm font-medium text-text">
                      {t('freeTools.invoice.qty')}
                    </label>
                    <input
                      id="inv-qty"
                      type="number"
                      min="1"
                      value={invQty}
                      onChange={(e) => setInvQty(e.target.value)}
                      className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                  <div>
                    <label htmlFor="inv-unit" className="block text-sm font-medium text-text">
                      {t('freeTools.invoice.unitPrice')}
                    </label>
                    <input
                      id="inv-unit"
                      type="number"
                      min="0"
                      step="0.01"
                      value={invUnit}
                      onChange={(e) => setInvUnit(e.target.value)}
                      className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-card border border-border bg-surface-2 p-4">
                <div>
                  <span className="text-xs text-text-muted">{t('freeTools.invoice.total')}</span>
                  <p className="font-display text-2xl font-semibold text-primary tabular-nums">
                    {fmt(invTotal)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="min-h-11 rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
                >
                  {t('freeTools.invoice.print')}
                </button>
              </div>
            </div>
          ) : null}

          {active === 'margin' ? (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="m-cost" className="block text-sm font-medium text-text">
                    {t('freeTools.margin.cost')}
                  </label>
                  <input
                    id="m-cost"
                    type="number"
                    min="0"
                    step="0.01"
                    value={mCost}
                    onChange={(e) => setMCost(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
                <div>
                  <label htmlFor="m-price" className="block text-sm font-medium text-text">
                    {t('freeTools.margin.price')}
                  </label>
                  <input
                    id="m-price"
                    type="number"
                    min="0"
                    step="0.01"
                    value={mPrice}
                    onChange={(e) => setMPrice(e.target.value)}
                    className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                  />
                </div>
              </div>
              <dl className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.margin.profit')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-primary tabular-nums">
                    {fmt(mProfit)} <span className="text-xs">{t('freeTools.currency')}</span>
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.margin.marginPercent')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(mMarginPct)}%
                  </dd>
                </div>
                <div className="rounded-card border border-border bg-surface-2 p-4">
                  <dt className="text-xs text-text-muted">{t('freeTools.margin.markupPercent')}</dt>
                  <dd className="mt-1 font-display text-xl font-semibold text-text tabular-nums">
                    {fmt(mMarkupPct)}%
                  </dd>
                </div>
              </dl>
            </div>
          ) : null}

          {active === 'shopNames' ? (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t('freeTools.names.category')}>
                {NAME_CATEGORIES.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setNameCat(cat)}
                    className={
                      nameCat === cat
                        ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                        : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm text-text'
                    }
                  >
                    {t(`freeTools.names.${cat}`)}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setNameSeed((s) => s + 1)}
                  className="min-h-11 rounded-button border border-border-input bg-surface-2 px-4 text-sm font-semibold text-text"
                >
                  {t('freeTools.names.generate')}
                </button>
              </div>
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {generatedNames.map((n) => (
                  <li
                    key={n}
                    className="rounded-card border border-border bg-surface-2 p-4 text-base font-medium text-text"
                  >
                    {n}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      </section>
    </MarketingLayout>
  );
}
