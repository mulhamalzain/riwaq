import { useEffect, useState, type ReactNode } from 'react';
import { Navigate } from 'react-router';
import { Splash } from '../Splash';
import { ApiError, refreshSession } from './api';
import { loadSavedMe } from './savedSession';
import { useSession } from './session';
import { loadMe } from './tenant';

type Need = 'user' | 'tenant' | 'platform_admin';

/**
 * Restores the session from the HttpOnly refresh cookie on first load, then gates the page:
 *  - need="user":   logged in (onboarding)
 *  - need="tenant": logged in and inside a tenant (everything else). With no internet it opens
 *    with the profile saved on this device (M6.7); the session is renewed on the next request.
 */
export function RequireSession({ need, children }: { need: Need; children: ReactNode }) {
  const token = useSession((s) => s.accessToken);
  const me = useSession((s) => s.me);
  const [state, setState] = useState<'checking' | 'ready' | 'anonymous' | 'no-tenant' | 'forbidden'>('checking');

  useEffect(() => {
    let cancelled = false;
    function openSaved() {
      const saved = need === 'tenant' ? loadSavedMe() : null;
      if (!saved) return 'anonymous' as const;
      useSession.getState().setMe(saved);
      return 'ready' as const;
    }
    async function restore() {
      const session = token !== null ? 'ok' : await refreshSession();
      if (session === 'rejected') return 'anonymous' as const;
      if (session === 'offline') return openSaved();
      if (need === 'user') return 'ready' as const;
      if (need === 'platform_admin') {
        const currentToken = useSession.getState().accessToken;
        if (!currentToken) return 'anonymous' as const;
        try {
          const res = await fetch('/api/v1/admin/2fa/status', {
            headers: { Authorization: `Bearer ${currentToken}` },
          });
          if (res.status === 401) return 'anonymous' as const;
          if (!res.ok) return 'forbidden' as const;
          return 'ready' as const;
        } catch {
          return 'forbidden' as const;
        }
      }
      if (me) return 'ready' as const;
      try {
        await loadMe();
        return 'ready' as const;
      } catch (err) {
        if (err instanceof ApiError && (err.code === 'NETWORK' || err.status >= 500)) return openSaved();
        return 'no-tenant' as const;
      }
    }
    void restore().then((s) => {
      if (!cancelled) setState(s);
    });
    return () => {
      cancelled = true;
    };
    // Run once per mount: later token changes come from this app's own flows.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (state === 'checking') {
    return <Splash />;
  }
  if (state === 'anonymous' || (need === 'tenant' && state === 'ready' && me === null)) return <Navigate to="/login" replace />;
  if (state === 'no-tenant') return <Navigate to="/onboarding" replace />;
  if (state === 'forbidden') return <Navigate to="/" replace />;
  return <>{children}</>;
}
