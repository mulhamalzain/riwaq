import { CaretDown, DotsThree, Plus, SignOut, Storefront } from '@phosphor-icons/react';
import { BRAND } from '@riwaq/brand';
import { Menu } from '@riwaq/ui';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink, useLocation, useNavigate } from 'react-router';
import { AssistantLauncher } from '../assistant/AssistantPanel';
import { useAssistant } from '../assistant/store';
import { moduleOn } from '../lib/modules';
import { useSession } from '../lib/session';
import { enterTenant, logout } from '../lib/tenant';
import { useConfig } from './data';
import { NavIcon } from './icons';

const LINK =
  'flex min-h-11 items-center gap-3 rounded-button px-3 py-2 text-base text-text hover:bg-surface-2 aria-[current=page]:bg-primary-tint aria-[current=page]:text-primary';
/** Phone bottom bar: icon above a short name, equal widths, nothing cut off. */
const TAB =
  'max-md:min-h-14 max-md:flex-col max-md:justify-center max-md:gap-1 max-md:px-1 max-md:text-center max-md:text-xs max-md:leading-tight';
const BOTTOM_TABS = 4;

/** Shop name and business type, always visible; opens the list of the person's shops. */
function ShopMenu() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const me = useSession((s) => s.me);
  const [busy, setBusy] = useState(false);
  if (!me) return null;

  async function enter(id: string) {
    if (id === me?.tenant.id) return;
    setBusy(true);
    await enterTenant(id);
    // A full load: nothing from the other shop (cart, assistant, lists) may stay in memory.
    window.location.assign('/home');
  }

  async function signOut() {
    setBusy(true);
    try {
      await logout();
    } finally {
      navigate('/login', { replace: true });
    }
  }

  return (
    <Menu
      label={t('shell.shopMenu', { name: me.tenant.name })}
      align="start"
      className="inline-flex min-h-11 items-center gap-2 rounded-button border border-border px-3 py-1 text-start text-text hover:bg-surface-2"
      trigger={
        <>
          <Storefront aria-hidden className="size-5 shrink-0 text-primary" />
          <span className="flex flex-col">
            <span className="text-sm font-semibold wrap-break-word">{me.tenant.name}</span>
            <span className="text-xs text-text-muted">{me.tenant.business_type_name}</span>
          </span>
          <CaretDown aria-hidden className="size-4 shrink-0" />
        </>
      }
      items={[
        ...me.tenants.map((s) => ({
          label: t('shell.shop', { name: s.name, type: s.business_type_name }),
          icon: <Storefront aria-hidden className="size-5 shrink-0" />,
          current: s.id === me.tenant.id,
          disabled: busy,
          onSelect: () => void enter(s.id),
        })),
        { label: t('shell.newShop'), icon: <Plus aria-hidden className="size-5 shrink-0" />, onSelect: () => navigate('/onboarding') },
        { label: t('auth.logout'), icon: <SignOut aria-hidden className="size-5 shrink-0 rtl:-scale-x-100" />, disabled: busy, onSelect: () => void signOut() },
      ]}
    />
  );
}

/** Signed-in layout: header + navigation drawn from the published config (PRD 9.1). */
export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const location = useLocation();
  const config = useConfig();
  const token = useSession((st) => st.accessToken);
  const [announcements, setAnnouncements] = useState<{ id: string; title: string; body: string }[]>([]);
  const [dismissedIds, setDismissedIds] = useState<string[]>([]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    fetch('/api/v1/support/announcements', {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (r) =>
        r.ok ? ((await r.json()) as { items?: { id: string; title: string; body: string }[] }) : null,
      )
      .then((res) => {
        if (active && res?.items) setAnnouncements(res.items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token]);

  const visibleAnnouncement = announcements.find((a) => !dismissedIds.includes(a.id)) ?? null;
  // «المزيد» belongs to one visit (location.key): any navigation, also back to the same screen or a
  // link to the screen already open, closes it, so it never stays over a form's «حفظ».
  const [more, setMore] = useState<string | null>(null);
  const canSell = useSession((st) => st.me?.permissions.includes('pos.sell') ?? false);
  const hasTables = useSession((st) => st.me?.profile.tables ?? false);
  const seesKitchen = useSession((st) => st.me?.permissions.includes('kds.view') ?? false);
  // M11.1: shops that sell goods keep stock; service shops do not see the screen.
  const seesStock = useSession((st) => (st.me?.permissions.includes('inventory.view') ?? false) && st.me?.profile.kind === 'product');
  // M11.4: food shops write recipes (who may edit the catalogue).
  const seesRecipes = useSession((st) => (st.me?.profile.recipes ?? false) && (st.me?.permissions.includes('catalog.edit') ?? false));
  // M11.11: owners and managers manage branches.
  const managesBranches = useSession((st) => st.me?.permissions.includes('branches.manage') ?? false);
  const managesOrders = useSession((st) => st.me?.permissions.includes('orders.manage') ?? false);
  const seesExpenses = useSession((st) => st.me?.permissions.includes('expenses.view') ?? false);
  const seesReports = useSession((st) => st.me?.permissions.includes('reports.financial') ?? false);
  // M12.1: the owner sets the shop's loyalty program.
  const setsLoyalty = useSession((st) => st.me?.permissions.includes('settings.edit') ?? false);
  const canDesign = useSession((st) => st.me?.permissions.includes('builder.edit') ?? false);
  const canAsk = useSession((st) => st.me?.permissions.includes('ai.use') ?? false);
  const assistantOpen = useAssistant((s) => s.open) && canAsk;
  const showPos = canSell && moduleOn(config.data?.config, 'pos'); // M7.7e: module off hides the link
  const views = new Map((config.data?.config.views ?? []).map((v) => [v.key, v]));
  const items = (config.data?.config.navigation ?? []).filter((n) => !n.hidden && views.get(n.view) && !views.get(n.view)?.hidden);
  const moreOpen = more === location.key;

  useEffect(() => {
    // Phones: the assistant is a bottom sheet; going to another screen closes it so it never
    // covers that screen's buttons (the request itself keeps running).
    if (window.matchMedia?.('(max-width: 47.99rem)').matches) useAssistant.getState().setOpen(false);
  }, [location.pathname]);

  // The shop's screens come with its config; until it arrives only «الرئيسية» is drawn. Drawing the
  // other links first made the bottom bar reorder under the finger on phones (measured 2026-12-09:
  // «المخزون» sat in the bar, then moved under «المزيد» when the screens arrived).
  const ready = config.data !== undefined || config.isError;
  const links = [
    { to: '/home', icon: 'home', label: t('nav.home') },
    ...(!ready ? [] : [
      ...(showPos ? [{ to: '/pos', icon: 'cash', label: t('nav.pos') }] : []),
      // M10.1: shops that seat customers take orders on tables.
      ...(showPos && hasTables ? [{ to: '/tables', icon: 'tables', label: t('nav.tables') }] : []),
      // M10.2: the kitchen screen, for anyone allowed to see it (the «المطبخ» role sees it too).
      ...(seesKitchen && hasTables ? [{ to: '/kitchen', icon: 'kitchen', label: t('nav.kitchen') }] : []),
      ...items.map((n) => ({ to: `/app/${n.view}`, icon: n.icon, label: views.get(n.view)?.label ?? '' })),
      ...(seesStock ? [{ to: '/stock', icon: 'stock', label: t('nav.stock') }] : []),
      ...(seesRecipes ? [{ to: '/recipes', icon: 'recipes', label: t('nav.recipes') }] : []),
      ...(managesBranches ? [{ to: '/branches', icon: 'branches', label: t('nav.branches') }] : []),
      ...(setsLoyalty ? [{ to: '/loyalty', icon: 'loyalty', label: t('nav.loyalty') }] : []),
      ...(managesOrders ? [{ to: '/orders', icon: 'receipt', label: t('nav.orders') }] : []),
      ...(managesOrders ? [{ to: '/quotes', icon: 'receipt', label: t('nav.quotes') }] : []),
      ...(seesExpenses ? [{ to: '/expenses', icon: 'receipt', label: t('nav.expenses') }] : []),
      ...(seesReports ? [{ to: '/reports', icon: 'chart', label: t('nav.reports') }] : []),
      ...(setsLoyalty ? [{ to: '/storefront', icon: 'branches', label: t('nav.storefront') }] : []),
      ...(setsLoyalty ? [{ to: '/subscription', icon: 'receipt', label: t('nav.subscription') }] : []),
      ...(setsLoyalty ? [{ to: '/settings/devices', icon: 'receipt', label: t('nav.devices') }] : []),
      // M12.3: gift cards are sold at the till.
      ...(showPos ? [{ to: '/gift-cards', icon: 'gift', label: t('nav.giftCards') }] : []),
      ...(canDesign ? [{ to: '/designer', icon: 'designer', label: t('nav.designer') }] : []),
    ]),
  ];
  const tabs = links.length > BOTTOM_TABS + 1 ? links.slice(0, BOTTOM_TABS) : links;
  const rest = links.slice(tabs.length);

  // aria-current marks the menu item of the screen shown.
  const CURRENT_PAGE = { 'aria-current': 'page' } as const;
  // M10.7: the cashier on a table («/pos?table=…») belongs to «الطاولات» in the menu.
  const tableMode = location.pathname === '/pos' && new URLSearchParams(location.search).has('table');
  const link = (l: (typeof links)[number], tab: boolean) => {
    const content = (
      <>
        <NavIcon name={l.icon} className="size-5 shrink-0" />
        <span className="wrap-break-word">{l.label}</span>
      </>
    );
    const className = tab ? `${LINK} ${TAB}` : LINK;
    if (tableMode && (l.to === '/pos' || l.to === '/tables')) {
      return <Link to={l.to} className={className} {...(l.to === '/tables' ? CURRENT_PAGE : {})}>{content}</Link>;
    }
    return <NavLink to={l.to} end={l.to === '/pos' || l.to === '/home'} className={className}>{content}</NavLink>;
  };

  return (
    // The desktop assistant panel sits beside the page, never over it (cashier buttons stay free).
    <div className={`flex min-h-dvh flex-col ${assistantOpen ? 'md:pe-96' : ''}`}>
      <header className="flex items-center justify-between gap-3 border-b border-border bg-surface px-4 py-2 print:hidden">
        <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1">
          <p className="font-display text-xl text-primary">{BRAND.nameAr}</p>
          <ShopMenu />
        </div>
        {canAsk ? <AssistantLauncher /> : null}
      </header>
      {visibleAnnouncement ? (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-primary-tint px-4 py-2 text-sm text-primary print:hidden"
        >
          <p className="wrap-break-word">
            <strong className="font-semibold">{visibleAnnouncement.title}: </strong>
            {visibleAnnouncement.body}
          </p>
          <button
            type="button"
            onClick={() => setDismissedIds((prev) => [...prev, visibleAnnouncement.id])}
            className="min-h-11 rounded-button px-3 text-xs font-medium text-primary hover:bg-surface"
          >
            {t('admin.announcements.dismiss')}
          </button>
        </div>
      ) : null}
      <div className="flex flex-1 flex-col md:flex-row">
        <nav aria-label={t('renderer.navLabel')}
          className="border-border bg-surface print:hidden max-md:fixed max-md:inset-x-0 max-md:bottom-0 max-md:z-30 max-md:border-t md:w-60 md:shrink-0 md:border-e">
          {rest.length ? (
            <div id="nav-more" className={`max-md:border-b max-md:border-border max-md:p-2 md:hidden ${moreOpen ? '' : 'hidden'}`}>
              <ul className="flex max-h-[60dvh] flex-col gap-1 overflow-y-auto">
                {moreOpen ? rest.map((l) => <li key={l.to}>{link(l, false)}</li>) : null}
              </ul>
            </div>
          ) : null}
          <ul className="flex p-1 md:flex-col md:gap-1 md:p-2">
            {tabs.map((l) => <li key={l.to} className="max-md:flex-1">{link(l, true)}</li>)}
            {rest.length ? (
              <li className="max-md:flex-1 md:hidden">
                <button type="button" aria-expanded={moreOpen} aria-controls="nav-more" className={`${LINK} ${TAB} w-full`}
                  onClick={() => setMore(moreOpen ? null : location.key)}>
                  <DotsThree aria-hidden className="size-5 shrink-0" />
                  <span>{t('shell.more')}</span>
                </button>
              </li>
            ) : null}
            {rest.map((l) => <li key={l.to} className="max-md:hidden">{link(l, false)}</li>)}
          </ul>
        </nav>
        {/* Room for the phone bottom bar. */}
        <div className="min-w-0 flex-1 max-md:pb-20">{children}</div>
      </div>
    </div>
  );
}
