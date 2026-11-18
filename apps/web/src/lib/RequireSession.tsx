import { Skeleton } from '@riwaq/ui';
import { useEffect, useState, type ReactNode } from 'react';
import { Navigate } from 'react-router';
import { refreshSession } from './api';
import { useSession } from './session';
import { loadMe } from './tenant';

type Need = 'user' | 'tenant';

/**
 * Restores the session from the HttpOnly refresh cookie on first load, then gates the page:
 *  - need="user":   logged in (onboarding)
 *  - need="tenant": logged in and inside a tenant (everything else)
 */
export function RequireSession({ need, children }: { need: Need; children: ReactNode }) {
  const token = useSession((s) => s.accessToken);
  const me = useSession((s) => s.me);
  const [state, setState] = useState<'checking' | 'ready' | 'anonymous' | 'no-tenant'>('checking');

  useEffect(() => {
    let cancelled = false;
    async function restore() {
      const hasToken = token !== null || (await refreshSession());
      if (!hasToken) return 'anonymous' as const;
      if (need === 'user') return 'ready' as const;
      if (me) return 'ready' as const;
      try {
        await loadMe();
        return 'ready' as const;
      } catch {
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
    return (
      <div className="mx-auto flex max-w-sm flex-col gap-3 px-4 py-12" aria-busy="true">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (state === 'anonymous') return <Navigate to="/login" replace />;
  if (state === 'no-tenant') return <Navigate to="/onboarding" replace />;
  return <>{children}</>;
}
