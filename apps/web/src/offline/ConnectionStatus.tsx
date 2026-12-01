import { Button, Chip } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ReviewDialog } from './ReviewDialog';
import { db, flushOutbox, pendingCount } from './outbox';

export function useOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener('online', up);
    window.addEventListener('offline', down);
    return () => {
      window.removeEventListener('online', up);
      window.removeEventListener('offline', down);
    };
  }, []);
  return online;
}

/**
 * Always-visible connection state in the cashier (PRD 13.2): online / offline with the number
 * of queued sales / syncing. Flushes the outbox on reconnect and every 15 seconds.
 */
export function ConnectionStatus({ tenantId }: { tenantId: string }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const online = useOnline();
  const [pending, setPending] = useState(0);
  const [review, setReview] = useState(0);
  const [syncing, setSyncing] = useState(false);

  const refresh = useCallback(async () => {
    setPending(await pendingCount(tenantId));
    setReview(await db.outbox.where('[tenantId+status]').equals([tenantId, 'review']).count());
  }, [tenantId]);

  const sync = useCallback(async () => {
    if (!navigator.onLine) return;
    setSyncing(true);
    try {
      const result = await flushOutbox(tenantId);
      if (result.sent > 0) await client.invalidateQueries({ queryKey: ['shift-report'] });
    } finally {
      setSyncing(false);
      await refresh();
    }
  }, [tenantId, client, refresh]);

  useEffect(() => {
    const first = setTimeout(() => void (online ? sync() : refresh()), 0);
    const tick = setInterval(() => void refresh(), 2000);
    const flush = setInterval(() => void sync(), 15_000);
    return () => {
      clearTimeout(first);
      clearInterval(tick);
      clearInterval(flush);
    };
  }, [online, sync, refresh]);

  const label = !online
    ? t('offline.offline', { count: pending })
    : syncing
      ? t('offline.syncing')
      : pending > 0
        ? t('offline.pending', { count: pending })
        : t('offline.online');

  return (
    <div role="status" aria-label={t('offline.status')} className="flex flex-wrap items-center gap-2">
      <Chip tone={online ? (pending > 0 ? 'warning' : 'success') : 'danger'}>{label}</Chip>
      {online && pending > 0 && !syncing ? (
        <Button variant="ghost" onClick={() => void sync()}>{t('offline.sendNow')}</Button>
      ) : null}
      {review > 0 ? <ReviewDialog tenantId={tenantId} count={review} onRetry={sync} /> : null}
    </div>
  );
}
