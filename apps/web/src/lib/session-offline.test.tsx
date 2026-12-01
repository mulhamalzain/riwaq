import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { api, refreshSession } from './api';
import { RequireSession } from './RequireSession';
import { loadSavedMe, saveMe } from './savedSession';
import { useSession, type Me } from './session';

const ME: Me = {
  user: { id: 'u', display_name: 'أحمد', phone: '0500000000', email: 'x@example.com' },
  tenant: { id: 't', name: 'مقهى', business_type: 'cafe', business_type_name: 'مقهى' },
  tenants: [], profile: { kind: 'product', screens: [], ask: [] }, role: { key: 'owner', name: 'المالك' }, permissions: ['pos.sell'],
};
const json = (status: number, body: unknown = {}) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

function open() {
  render(
    <MemoryRouter initialEntries={['/pos']}>
      <Routes>
        <Route path="/pos" element={<RequireSession need="tenant"><p>الكاشير</p></RequireSession>} />
        <Route path="/login" element={<p>تسجيل الدخول</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  localStorage.clear();
  useSession.getState().clear();
});
afterEach(() => vi.unstubAllGlobals());

describe('session without internet (M6.7)', () => {
  it('opens with the saved profile when the server cannot be reached', async () => {
    saveMe(ME);
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    open();
    expect(await screen.findByText('الكاشير')).toBeInTheDocument();
    expect(useSession.getState().me?.tenant.id).toBe('t');
    expect(useSession.getState().accessToken).toBeNull();
  });

  it('treats a server that is down like no internet, not like a signed-out user', async () => {
    saveMe(ME);
    vi.stubGlobal('fetch', vi.fn(async () => json(502)));
    open();
    expect(await screen.findByText('الكاشير')).toBeInTheDocument();
  });

  it('goes to sign-in when the server refuses the session, and forgets the profile', async () => {
    saveMe(ME);
    vi.stubGlobal('fetch', vi.fn(async () => json(401, { code: 'SESSION_EXPIRED', message: 'انتهت الجلسة.' })));
    open();
    expect(await screen.findByText('تسجيل الدخول')).toBeInTheDocument();
    expect(loadSavedMe()).toBeNull();
  });

  it('goes to sign-in without a saved profile', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    open();
    expect(await screen.findByText('تسجيل الدخول')).toBeInTheDocument();
  });

  it('keeps no phone or email on the device and expires after 7 days', () => {
    saveMe(ME);
    expect(JSON.stringify(localStorage)).not.toMatch(/0500000000|example/);
    vi.useFakeTimers({ now: Date.now() + 7 * 24 * 3600_000 + 1000 });
    expect(loadSavedMe()).toBeNull();
    vi.useRealTimers();
  });

  it('renews the session before the first request once back online', async () => {
    useSession.getState().setMe(ME);
    const calls: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${url} ${(init?.headers as Record<string, string>).authorization ?? ''}`.trim());
      return json(200, { access_token: 'new' });
    }));
    await api('/catalog');
    expect(calls).toEqual(['/api/v1/auth/refresh', '/api/v1/catalog Bearer new']);
  });

  it('an expired token with no internet is a network problem, so a sale is kept and queued', async () => {
    useSession.getState().setMe(ME);
    useSession.getState().setAccessToken('old');
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/auth/refresh')) throw new TypeError('offline');
      return json(401, { code: 'SESSION_EXPIRED', message: 'x' });
    }));
    await expect(api('/sales', { method: 'POST', body: {} })).rejects.toMatchObject({ code: 'NETWORK' });
  });

  it('a session refused after coming back asks to sign in again', async () => {
    saveMe(ME);
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    open();
    await screen.findByText('الكاشير');
    vi.stubGlobal('fetch', vi.fn(async () => json(401)));
    expect(await refreshSession()).toBe('rejected');
    expect(await screen.findByText('تسجيل الدخول')).toBeInTheDocument();
  });
});
