import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

interface TemplateItem {
  key: string;
  name: string;
  description: string;
  kind: string;
}

export function AdminTemplatesPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [items, setItems] = useState<TemplateItem[]>([]);
  const [savedKey, setSavedKey] = useState('');

  useEffect(() => {
    let active = true;
    fetch('/api/v1/admin/templates', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then(async (r) => (r.ok ? ((await r.json()) as { items?: TemplateItem[] }) : null))
      .then((res) => {
        if (active && res?.items) setItems(res.items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token]);

  function updateItem(key: string, field: 'name' | 'description', value: string) {
    setItems((prev) =>
      prev.map((x) => (x.key === key ? { ...x, [field]: value } : x)),
    );
  }

  async function saveTemplate(item: TemplateItem) {
    setSavedKey('');
    const res = await fetch(`/api/v1/admin/templates/${item.key}`, {
      method: 'PATCH',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ name: item.name, description: item.description }),
    });
    if (res.ok) setSavedKey(item.key);
  }

  return (
    <AdminLayout>
      <div className="space-y-6">
        <div>
          <h1 className="font-display text-2xl font-semibold text-text">
            {t('admin.templates.title')}
          </h1>
          <p className="mt-1 text-sm text-text-muted">{t('admin.templates.subtitle')}</p>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <article
              key={item.key}
              className="space-y-3 rounded-card border border-border bg-surface p-4"
            >
              <p className="text-xs text-text-muted">{item.key}</p>
              <div>
                <label htmlFor={`tpl-name-${item.key}`} className="block text-xs text-text-muted">
                  {t('admin.templates.nameLabel')}
                </label>
                <input
                  id={`tpl-name-${item.key}`}
                  type="text"
                  value={item.name}
                  onChange={(e) => updateItem(item.key, 'name', e.target.value)}
                  className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                />
              </div>
              <div>
                <label htmlFor={`tpl-desc-${item.key}`} className="block text-xs text-text-muted">
                  {t('admin.templates.descLabel')}
                </label>
                <input
                  id={`tpl-desc-${item.key}`}
                  type="text"
                  value={item.description}
                  onChange={(e) => updateItem(item.key, 'description', e.target.value)}
                  className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
                />
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => void saveTemplate(item)}
                  className="min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary"
                >
                  {t('admin.templates.save')}
                </button>
                {savedKey === item.key ? (
                  <span className="text-sm text-success">{t('admin.templates.saved')}</span>
                ) : null}
              </div>
            </article>
          ))}
        </div>
      </div>
    </AdminLayout>
  );
}
