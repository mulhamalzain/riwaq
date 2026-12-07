import { Button, Card, Chip, Dialog, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { useBranches, type Branch } from '../stock/api';
import { CLOCK_STEPS, formatClock } from './clock';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** Add or edit one branch: name, address, hours, and (when editing) whether it works. */
function BranchDialog({ branch, onSaved }: { branch?: Branch; onSaved: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [address, setAddress] = useState('');
  const [opens, setOpens] = useState('');
  const [closes, setCloses] = useState('');
  const [active, setActive] = useState(true);
  const [error, setError] = useState('');
  const title = branch ? t('branches.edit', { name: branch.name }) : t('branches.add');
  const marks = { am: t('branches.am'), pm: t('branches.pm') };
  const clockSelect = (label: string, value: string, onChange: (v: string) => void) => (
    <label className="flex flex-col gap-1 text-sm text-text">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className={SELECT}>
        <option value="">{t('branches.noTime')}</option>
        {CLOCK_STEPS.map((c) => <option key={c} value={c}>{formatClock(c, marks)}</option>)}
      </select>
    </label>
  );

  function reset(next: boolean) {
    if (next) {
      setName(branch?.name ?? '');
      setAddress(branch?.address ?? '');
      setOpens(branch?.opens ?? '');
      setCloses(branch?.closes ?? '');
      setActive(branch?.active ?? true);
      setError('');
    }
    setOpen(next);
  }

  async function save(): Promise<boolean> {
    if (!name.trim()) {
      setError(t('branches.nameError'));
      return false;
    }
    const body = { name: name.trim(), address: address.trim() || null, opens: opens || null, closes: closes || null };
    try {
      if (branch) await api(`/branches/${branch.id}`, { method: 'PATCH', body: { ...body, active } });
      else await api('/branches', { method: 'POST', body });
      await onSaved(t('branches.saved', { name: name.trim() }));
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  return (
    <Dialog open={open} onOpenChange={reset}
      trigger={branch
        ? <Button variant="secondary" aria-label={title}>{t('branches.editShort')}</Button>
        : <Button>{t('branches.add')}</Button>}
      title={title} confirmLabel={t('stock.save')} cancelLabel={t('stock.cancel')} onConfirm={save}>
      <div className="flex flex-col gap-3">
        <TextField label={t('branches.name')} value={name} maxLength={120} onChange={(e) => { setName(e.target.value); setError(''); }} />
        <TextField label={t('branches.address')} value={address} maxLength={300} onChange={(e) => setAddress(e.target.value)} />
        <div className="grid gap-3 sm:grid-cols-2">
          {clockSelect(t('branches.opens'), opens, setOpens)}
          {clockSelect(t('branches.closes'), closes, setCloses)}
        </div>
        {branch ? (
          <label className="flex min-h-11 items-center gap-2 text-text">
            <input type="checkbox" checked={active} onChange={(e) => { setActive(e.target.checked); setError(''); }} className="size-5 accent-primary" />
            {t('branches.active')}
          </label>
        ) : null}
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </div>
    </Dialog>
  );
}

/** M11.11: the shop's branches: add, edit hours and address, stop or restart. */
export function BranchesPage() {
  const { t } = useTranslation();
  const branches = useBranches();
  const client = useQueryClient();
  const canManage = useSession((s) => s.me?.permissions.includes('branches.manage') ?? false);
  const [notice, setNotice] = useState('');
  const saved = async (message: string) => {
    await client.invalidateQueries({ queryKey: ['branches'] });
    setNotice(message);
  };

  return (
    <main className="flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('branches.title')}</h1>
        {canManage ? <BranchDialog onSaved={saved} /> : null}
      </div>
      <p className="text-sm text-text-muted">{t('branches.hint')}</p>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {branches.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
      ) : branches.isError ? (
        <p role="status" className="text-text">{branches.error.message}</p>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {(branches.data?.items ?? []).map((b) => (
            <li key={b.id}>
              <Card className="flex h-full flex-col gap-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-lg font-semibold text-text wrap-break-word">{b.name}</h2>
                  <Chip tone={b.active ? 'success' : 'neutral'}>{t(b.active ? 'branches.on' : 'branches.off')}</Chip>
                </div>
                {b.address ? <p className="text-text-muted wrap-break-word">{b.address}</p> : null}
                <p className="text-sm text-text tabular-nums">
                  {b.opens && b.closes
                    ? t('branches.hours', { opens: formatClock(b.opens, { am: t('branches.am'), pm: t('branches.pm') }), closes: formatClock(b.closes, { am: t('branches.am'), pm: t('branches.pm') }) })
                    : t('branches.noHours')}
                </p>
                {canManage ? <div className="mt-auto pt-2"><BranchDialog branch={b} onSaved={saved} /></div> : null}
              </Card>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
