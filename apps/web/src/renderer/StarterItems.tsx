import { Button } from '@riwaq/ui';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';

/** For an empty list: adds starter items that fit the shop's business type (UX-1.2). */
export function StarterItems() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const known = useSession((s) => s.me?.tenant.business_type !== 'other');
  const add = useMutation({
    mutationFn: () => api<{ added: number }>('/data/products/add-samples', { method: 'POST' }),
    onSuccess: () => Promise.all([client.invalidateQueries({ queryKey: ['records', 'product'] }), client.invalidateQueries({ queryKey: ['catalog'] })]),
  });
  if (!known) return null;
  return (
    <div className="flex flex-col items-center gap-2">
      <Button variant="secondary" loading={add.isPending} onClick={() => add.mutate()}>{t('pos.starter')}</Button>
      <p className="text-sm text-text-muted">{t('pos.starterHint')}</p>
      {add.isError ? <p role="alert" className="text-sm text-danger">{add.error instanceof ApiError ? add.error.message : t('errors.unexpected')}</p> : null}
    </div>
  );
}
