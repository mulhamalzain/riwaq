import { Button, Dialog, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError } from './api';

/** M11.12: cancel with a required reason (purchase orders and transfers). */
export function CancelDialog({ title, onCancel }: { title: string; onCancel: (reason: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [error, setError] = useState<string>();

  async function confirm(): Promise<boolean> {
    if (!reason.trim()) {
      setError(t('cancel.reasonError'));
      return false;
    }
    try {
      await onCancel(reason.trim());
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (next) { setReason(''); setError(undefined); } setOpen(next); }}
      trigger={<Button variant="secondary">{title}</Button>}
      title={title} description={t('cancel.hint')} tone="danger"
      confirmLabel={t('cancel.confirm')} cancelLabel={t('cancel.keep')} onConfirm={confirm}>
      <TextField label={t('cancel.reason')} value={reason} maxLength={200} error={error}
        onChange={(e) => { setReason(e.target.value); setError(undefined); }} />
    </Dialog>
  );
}
