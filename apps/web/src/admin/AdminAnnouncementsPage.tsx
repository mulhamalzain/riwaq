import { type FormEvent, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

const KINDS = ['info', 'warning', 'update'] as const;
const TARGETS = ['all', 'start', 'growth'] as const;

interface AnnouncementRow {
  id: string;
  title: string;
  body: string;
  kind: string;
  target_plan: string;
  active: boolean;
}

export function AdminAnnouncementsPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [items, setItems] = useState<AnnouncementRow[]>([]);
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [kind, setKind] = useState<(typeof KINDS)[number]>('info');
  const [targetPlan, setTargetPlan] = useState<(typeof TARGETS)[number]>('all');
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    fetch('/api/v1/admin/announcements', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then(async (r) => (r.ok ? ((await r.json()) as { items?: AnnouncementRow[] }) : null))
      .then((res) => {
        if (active && res?.items) setItems(res.items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token, tick]);

  async function handlePublish(e: FormEvent) {
    e.preventDefault();
    if (!title.trim() || !body.trim()) return;
    const res = await fetch('/api/v1/admin/announcements', {
      method: 'POST',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({
        title: title.trim(),
        body: body.trim(),
        kind,
        target_plan: targetPlan,
      }),
    });
    if (res.ok) {
      setTitle('');
      setBody('');
      setTick((n) => n + 1);
    }
  }

  async function toggleActive(item: AnnouncementRow) {
    await fetch(`/api/v1/admin/announcements/${item.id}`, {
      method: 'PATCH',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ active: !item.active }),
    });
    setTick((n) => n + 1);
  }

  return (
    <AdminLayout>
      <div className="space-y-8">
        <h1 className="font-display text-2xl font-semibold text-text">
          {t('admin.announcements.title')}
        </h1>

        <form
          onSubmit={handlePublish}
          className="space-y-4 rounded-card border border-border bg-surface p-6"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="ann-title" className="block text-xs text-text-muted">
                {t('admin.announcements.titleLabel')}
              </label>
              <input
                id="ann-title"
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="ann-kind" className="block text-xs text-text-muted">
                  {t('admin.announcements.kindLabel')}
                </label>
                <select
                  id="ann-kind"
                  value={kind}
                  onChange={(e) => setKind(e.target.value as (typeof KINDS)[number])}
                  className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                >
                  {KINDS.map((k) => (
                    <option key={k} value={k}>
                      {t(`admin.announcements.kinds.${k}`)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="ann-target" className="block text-xs text-text-muted">
                  {t('admin.announcements.targetLabel')}
                </label>
                <select
                  id="ann-target"
                  value={targetPlan}
                  onChange={(e) => setTargetPlan(e.target.value as (typeof TARGETS)[number])}
                  className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                >
                  {TARGETS.map((tp) => (
                    <option key={tp} value={tp}>
                      {t(`admin.announcements.targets.${tp}`)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </div>
          <div>
            <label htmlFor="ann-body" className="block text-xs text-text-muted">
              {t('admin.announcements.bodyLabel')}
            </label>
            <input
              id="ann-body"
              type="text"
              required
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            />
          </div>
          <button
            type="submit"
            className="min-h-11 rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
          >
            {t('admin.announcements.publish')}
          </button>
        </form>

        <div className="space-y-3">
          {items.length === 0 ? (
            <p className="rounded-card border border-border bg-surface p-4 text-sm text-text-muted">
              {t('admin.announcements.empty')}
            </p>
          ) : (
            items.map((item) => (
              <article
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-4"
              >
                <div>
                  <p className="font-semibold text-text">{item.title}</p>
                  <p className="text-xs text-text-muted">{item.body}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-surface-2 px-3 py-1 text-xs text-text">
                    {item.active
                      ? t('admin.announcements.active')
                      : t('admin.announcements.inactive')}
                  </span>
                  <button
                    type="button"
                    onClick={() => void toggleActive(item)}
                    className="min-h-11 rounded-button border border-border-input bg-surface px-3 text-sm text-text"
                  >
                    {t('admin.announcements.toggle')}
                  </button>
                </div>
              </article>
            ))
          )}
        </div>
      </div>
    </AdminLayout>
  );
}
