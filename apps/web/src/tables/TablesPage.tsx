import { Card, EmptyState, ShelfIllustration, Skeleton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useTables, type DiningTable } from './api';

const TONE: Record<DiningTable['status'], string> = {
  free: 'border-border bg-surface',
  busy: 'border-primary bg-primary-tint',
  bill: 'border-warning bg-surface',
};

/** M10.1 (PRD 13.8): every table with its state in words and colour (never colour alone). */
export function TablesPage() {
  const { t } = useTranslation();
  const tables = useTables();
  const sections = new Map<string, DiningTable[]>();
  for (const table of tables.data?.items ?? []) {
    const key = table.section ?? '';
    sections.set(key, [...(sections.get(key) ?? []), table]);
  }
  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="text-2xl text-text">{t('tables.title')}</h1>
      {tables.isPending ? (
        <div aria-busy="true" className="grid grid-cols-2 gap-3 sm:grid-cols-4"><Skeleton className="h-24" /><Skeleton className="h-24" /></div>
      ) : tables.isError ? (
        <p role="status" className="text-text">{tables.error.message}</p>
      ) : sections.size === 0 ? (
        <Card><EmptyState illustration={<ShelfIllustration />} text={t('tables.empty')} /></Card>
      ) : (
        [...sections.entries()].map(([section, list]) => (
          <section key={section} aria-label={section || t('tables.title')} className="flex flex-col gap-2">
            {section ? <h2 className="text-lg font-semibold text-text">{section}</h2> : null}
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {list.map((table) => (
                <li key={table.id}>
                  <Link to={`/pos?table=${table.id}`}
                    className={`flex min-h-24 flex-col justify-between gap-2 rounded-card border p-3 text-text hover:border-primary ${TONE[table.status]}`}>
                    <span className="text-lg font-semibold wrap-break-word">{table.name}</span>
                    <span className="flex flex-wrap items-center justify-between gap-2 text-sm">
                      <span className={table.status === 'bill' ? 'font-medium text-warning' : table.status === 'busy' ? 'font-medium text-primary' : 'text-text-muted'}>
                        {t(`tables.status.${table.status}`)}
                      </span>
                      <span className="text-text-muted">{t('tables.seats', { count: table.seats })}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </main>
  );
}
