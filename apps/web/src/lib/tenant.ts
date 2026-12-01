import { api } from './api';
import { forgetMe, saveMe } from './savedSession';
import { useSession, type Me } from './session';

/** Switch the session into a tenant and load the caller's profile and permissions. */
export async function enterTenant(tenantId: string): Promise<Me> {
  const res = await api<{ access_token: string }>('/auth/select-tenant', {
    method: 'POST',
    body: { tenant_id: tenantId },
  });
  useSession.getState().setAccessToken(res.access_token);
  return loadMe();
}

export async function loadMe(): Promise<Me> {
  const me = await api<Me>('/me');
  useSession.getState().setMe(me);
  saveMe(me);
  return me;
}

export async function logout(): Promise<void> {
  try {
    await api('/auth/logout', { method: 'POST', retry: false });
  } finally {
    forgetMe();
    useSession.getState().clear();
  }
}
