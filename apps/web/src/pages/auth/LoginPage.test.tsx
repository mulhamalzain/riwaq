import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../../i18n';
import { useSession } from '../../lib/session';
import { normalizeDigits } from '../../lib/digits';
import { LoginPage } from './LoginPage';

type Reply = { status: number; body?: unknown };

function mockServer(routes: Record<string, Reply | Reply[]>) {
  const calls: { path: string; body: unknown }[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace('/api/v1', '');
      calls.push({ path, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      const entry = routes[path];
      const reply = Array.isArray(entry) ? entry.shift() : entry;
      if (!reply) throw new Error(`unexpected call ${path}`);
      return new Response(reply.body === undefined ? null : JSON.stringify(reply.body), {
        status: reply.status,
        headers: { 'content-type': 'application/json' },
      });
    }),
  );
  return calls;
}

function renderLogin() {
  render(
    <MemoryRouter initialEntries={['/login']}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/onboarding" element={<h1>onboarding-page</h1>} />
        <Route path="/home" element={<h1>home-page</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => useSession.getState().clear());
afterEach(() => vi.unstubAllGlobals());

describe('normalizeDigits', () => {
  it('converts Arabic-Indic digits and strips spaces', () => {
    expect(normalizeDigits('٠٥٥ ١٢٣ ٤٥٦٧')).toBe('0551234567');
  });
});

describe('LoginPage', () => {
  it('rejects a malformed phone without calling the server', async () => {
    const calls = mockServer({});
    renderLogin();
    await userEvent.type(screen.getByLabelText(/رقم الجوال/), '12345');
    await userEvent.click(screen.getByRole('button', { name: 'أرسل الرمز' }));
    expect(screen.getByRole('alert')).toHaveTextContent('صيغة رقم الجوال غير صحيحة.');
    expect(calls).toEqual([]);
  });

  it('accepts Arabic digits, then a new user goes to onboarding', async () => {
    const calls = mockServer({
      '/auth/otp/request': { status: 204 },
      '/auth/otp/verify': { status: 200, body: { access_token: 'tok', memberships: [] } },
    });
    renderLogin();
    await userEvent.type(screen.getByLabelText(/رقم الجوال/), '٠٥٥١٢٣٤٥٦٧');
    await userEvent.click(screen.getByRole('button', { name: 'أرسل الرمز' }));
    expect(await screen.findByRole('heading', { name: 'أدخل رمز التحقق' })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/رمز التحقق/), '123456');
    await userEvent.click(screen.getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByText('onboarding-page')).toBeInTheDocument();
    expect(calls[0]).toEqual({ path: '/auth/otp/request', body: { phone: '0551234567' } });
    expect(useSession.getState().accessToken).toBe('tok');
  });

  it('shows the server Arabic message for a wrong code', async () => {
    mockServer({
      '/auth/otp/request': { status: 204 },
      '/auth/otp/verify': { status: 400, body: { code: 'INVALID_OTP', message: 'رمز التحقق غير صحيح.' } },
    });
    renderLogin();
    await userEvent.type(screen.getByLabelText(/رقم الجوال/), '0551234567');
    await userEvent.click(screen.getByRole('button', { name: 'أرسل الرمز' }));
    await userEvent.type(await screen.findByLabelText(/رمز التحقق/), '000000');
    await userEvent.click(screen.getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('رمز التحقق غير صحيح.');
  });

  it('enters the only tenant directly', async () => {
    mockServer({
      '/auth/otp/request': { status: 204 },
      '/auth/otp/verify': {
        status: 200,
        body: { access_token: 't1', memberships: [{ tenant_id: 'a', name: 'مقهى', status: 'active', role_key: 'owner' }] },
      },
      '/auth/select-tenant': { status: 200, body: { access_token: 't2' } },
      '/me': {
        status: 200,
        body: {
          user: { id: 'u', display_name: '', phone: '0551234567', email: null },
          tenant: { id: 'a', name: 'مقهى', business_type: 'cafe' },
          role: { key: 'owner', name: 'المالك' },
          permissions: [],
        },
      },
    });
    renderLogin();
    await userEvent.type(screen.getByLabelText(/رقم الجوال/), '0551234567');
    await userEvent.click(screen.getByRole('button', { name: 'أرسل الرمز' }));
    await userEvent.type(await screen.findByLabelText(/رمز التحقق/), '123456');
    await userEvent.click(screen.getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByText('home-page')).toBeInTheDocument();
    expect(useSession.getState().accessToken).toBe('t2');
    expect(useSession.getState().me?.tenant.name).toBe('مقهى');
  });
});
