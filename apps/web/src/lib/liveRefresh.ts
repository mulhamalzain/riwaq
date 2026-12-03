import { useQueryClient } from '@tanstack/react-query';
import { useEffect } from 'react';
import { useSession } from './session';

/**
 * Listens to a server stream (Server-Sent Events) and refreshes a query the moment the server
 * says something changed (M10.2/M10.3). Read with fetch because EventSource cannot send the
 * sign-in token. If the stream drops, the page's own refetch timer keeps it fresh.
 */
export function useLiveRefresh(path: string, queryKey: readonly unknown[]) {
  const client = useQueryClient();
  const token = useSession((s) => s.accessToken);
  const key = JSON.stringify(queryKey);
  useEffect(() => {
    if (!token) return;
    const stop = new AbortController();
    void (async () => {
      try {
        const res = await fetch(`/api/v1${path}`, { headers: { Authorization: `Bearer ${token}` }, signal: stop.signal });
        const reader = res.body?.getReader();
        const decoder = new TextDecoder();
        while (reader) {
          const { value, done } = await reader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          // On connect too: a change between the first load and the subscription is not lost.
          if (chunk.includes('data: changed') || chunk.includes(': connected')) {
            void client.invalidateQueries({ queryKey: JSON.parse(key) as unknown[] });
          }
        }
      } catch {
        // Stream closed or offline: the refetch timer takes over.
      }
    })();
    return () => stop.abort();
  }, [token, client, path, key]);
}
