import { SignOut } from '@phosphor-icons/react';
import { BRAND } from '@riwaq/brand';
import { Button } from '@riwaq/ui';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { NavLink, useNavigate } from 'react-router';
import { AssistantLauncher } from '../assistant/AssistantPanel';
import { useSession } from '../lib/session';
import { logout } from '../lib/tenant';
import { moduleOn } from '../lib/modules';
import { useConfig } from './data';
import { NavIcon } from './icons';

const LINK =
  'flex min-h-11 items-center gap-3 rounded-button px-3 text-base text-text hover:bg-surface-2 aria-[current=page]:bg-primary-tint aria-[current=page]:text-primary';

/** Signed-in layout: header + navigation drawn from the published config (PRD 9.1). */
export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const config = useConfig();
  const [busy, setBusy] = useState(false);
  const canSell = useSession((st) => st.me?.permissions.includes('pos.sell') ?? false);
  const canDesign = useSession((st) => st.me?.permissions.includes('builder.edit') ?? false);
  const canAsk = useSession((st) => st.me?.permissions.includes('ai.use') ?? false);
  const showPos = canSell && moduleOn(config.data?.config, 'pos'); // M7.7e: module off hides the link
  const views = new Map((config.data?.config.views ?? []).map((v) => [v.key, v]));
  const items = (config.data?.config.navigation ?? []).filter((n) => !n.hidden && views.get(n.view) && !views.get(n.view)?.hidden);

  async function signOut() {
    setBusy(true);
    try {
      await logout();
    } finally {
      navigate('/login', { replace: true });
    }
  }

  return (
    <div className="min-h-dvh">
      <header className="flex items-center justify-between gap-4 border-b border-border bg-surface px-4 py-3">
        <p className="font-display text-xl text-primary">{BRAND.nameAr}</p>
        <div className="flex items-center gap-2">
          {canAsk ? <AssistantLauncher /> : null}
          <Button variant="ghost" loading={busy} onClick={signOut} icon={<SignOut aria-hidden className="size-5 rtl:-scale-x-100" />}>
            {t('auth.logout')}
          </Button>
        </div>
      </header>
      <div className="flex flex-col md:flex-row">
        <nav aria-label={t('renderer.navLabel')} className="border-b border-border bg-surface md:min-h-[calc(100dvh-4rem)] md:w-60 md:border-b-0 md:border-e">
          {/* On phones this strip scrolls sideways; links inside are focusable, so it is reachable. */}
          <ul className="flex gap-1 overflow-x-auto p-2 md:flex-col">
            <li className="shrink-0">
              <NavLink to="/home" end className={LINK}>
                <NavIcon name="home" className="size-5" />
                {t('nav.home')}
              </NavLink>
            </li>
            {showPos ? (
              <li className="shrink-0">
                <NavLink to="/pos" className={LINK}>
                  <NavIcon name="cash" className="size-5" />
                  {t('nav.pos')}
                </NavLink>
              </li>
            ) : null}
            {canDesign ? (
              <li className="shrink-0">
                <NavLink to="/designer" className={LINK}>
                  <NavIcon name="designer" className="size-5" />
                  {t('nav.designer')}
                </NavLink>
              </li>
            ) : null}
            {items.map((item) => (
              <li key={item.view} className="shrink-0">
                <NavLink to={`/app/${item.view}`} className={LINK}>
                  <NavIcon name={item.icon} className="size-5" />
                  {views.get(item.view)?.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </div>
  );
}
