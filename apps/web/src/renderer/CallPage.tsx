import { Card, EmptyState, Skeleton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';
import { useConfig, useRecords } from './data';
import { KanbanBoard } from './views';

/** M9.2 (PRD 18.2 path 2): a read-only stage board for a TV in the waiting area. No buttons, no
 * menu: customers see their car's stage. It refreshes by itself every 10 seconds. */
export function CallPage() {
  const { t } = useTranslation();
  const { viewKey } = useParams();
  const cfg = useConfig().data?.config;
  const view = cfg?.views.find((v) => v.key === viewKey && !v.deleted_at && v.type === 'kanban' && v.call_screen);
  const entity = cfg?.entities.find((e) => e.key === view?.entity && !e.deleted_at);
  const records = useRecords(entity ?? { key: '', label: '', label_plural: '', storage: 'records', fields: [] }, Boolean(entity), 10_000);
  if (!cfg) return <main className="p-6"><Skeleton className="h-40" /></main>;
  if (!view || !entity) {
    return (
      <main className="p-6">
        <h1 className="sr-only">{t('renderer.notFound')}</h1>
        <Card><EmptyState text={t('renderer.notFound')} /></Card>
      </main>
    );
  }
  return (
    <main className="flex flex-col gap-6 p-6">
      <h1 className="font-display text-3xl text-text">{view.label}</h1>
      {records.data ? <KanbanBoard entity={entity} view={view} rows={records.data} /> : <Skeleton className="h-40" />}
    </main>
  );
}
