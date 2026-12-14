import { afterEach, describe, expect, it, vi } from 'vitest';
import { useAssistant } from './store';

function pendingFetch() {
  const seen: { signal?: AbortSignal } = {};
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    if (String(url).endsWith('/ai/quota')) return Promise.resolve(new Response('{}', { status: 500 }));
    seen.signal = init?.signal ?? undefined;
    return new Promise<Response>((_resolve, reject) => {
      init?.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')));
    });
  });
  vi.stubGlobal('fetch', fetchMock);
  return seen;
}

afterEach(() => {
  vi.unstubAllGlobals();
  useAssistant.setState({ status: 'idle', answer: null, error: null, controller: null, startedAt: null, applied: null });
});

describe('assistant store', () => {
  it('cancel really aborts the HTTP request and shows the cancelled text', async () => {
    const seen = pendingFetch();
    const asking = useAssistant.getState().ask('أضف خانة');
    expect(useAssistant.getState().status).toBe('waiting');
    expect(useAssistant.getState().startedAt).not.toBeNull();
    useAssistant.getState().cancel();
    await asking;
    expect(seen.signal?.aborted).toBe(true);
    expect(useAssistant.getState().status).toBe('error');
    expect(useAssistant.getState().error).toBe('أُلغي الطلب.');
  });

  it('shows the server message as is (e.g. busy after the timeout)', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(
          String(url).endsWith('/ai/quota')
            ? new Response('{}', { status: 500 })
            : new Response(JSON.stringify({ kind: 'busy', message: 'المساعد مشغول حاليًا. حاول بعد دقيقة.' }), {
                status: 200,
                headers: { 'content-type': 'application/json' },
              }),
        ),
      ),
    );
    await useAssistant.getState().ask('كم بعت اليوم؟');
    expect(useAssistant.getState().answer).toEqual({ kind: 'busy', message: 'المساعد مشغول حاليًا. حاول بعد دقيقة.' });
  });
});

describe('assistant store refreshes the screens', () => {
  it('reloads the published config and the catalog after «تطبيق» and after «تراجع»', async () => {
    const { queryClient } = await import('../queryClient');
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries').mockResolvedValue();
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        const body = String(url).endsWith('/ai/apply')
          ? { message: 'تم التطبيق.', undo_token: 'u1', undo_seconds: 15 }
          : {};
        return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } }));
      }),
    );
    useAssistant.setState({ answer: { kind: 'preview', proposal_id: 'p1' } as never });

    await useAssistant.getState().apply();
    expect(useAssistant.getState().applied?.token).toBe('u1');
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['config'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['catalog'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['loyalty'] }); // M12.b: stamp cards, points
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['promotions'] }); // M12.a: the owner's list and the till's

    invalidate.mockClear();
    await useAssistant.getState().undo();
    expect(useAssistant.getState().applied).toBeNull();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['config'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['catalog'] });
    invalidate.mockRestore();
  });
});
