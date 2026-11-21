import { afterEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { api, apiBlob } from './api';

afterEach(() => vi.unstubAllGlobals());

describe('api with files (M7.7g)', () => {
  it('sends FormData as is (the browser sets the multipart boundary)', async () => {
    const fetchMock = vi.fn((_url: string, init?: RequestInit) => {
      void init;
      return Promise.resolve(new Response('{"ok":true}', { status: 200, headers: { 'content-type': 'application/json' } }));
    });
    vi.stubGlobal('fetch', fetchMock);
    const form = new FormData();
    form.append('file', new Blob(['x'], { type: 'image/png' }), 'logo.png');
    await api('/branding/logo', { method: 'POST', body: form });
    const init = fetchMock.mock.calls[0]![1]!;
    expect(init.body).toBe(form);
    expect((init.headers as Record<string, string>)['content-type']).toBeUndefined();
  });

  it('apiBlob returns the file, or null when there is none', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(new Blob(['png'], { type: 'image/png' }), { status: 200, headers: { 'content-type': 'image/png' } }))));
    expect((await apiBlob('/branding/logo'))?.type).toBe('image/png');
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('{"code":"NOT_FOUND","message":"غير موجود."}', { status: 404 }))));
    expect(await apiBlob('/branding/logo')).toBeNull();
  });
});
