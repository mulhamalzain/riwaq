import { Plus } from '@phosphor-icons/react';
import type { Entity, View } from '@riwaq/config-schema';
import { Card, EmptyState, Skeleton } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';
import { ApiError } from '../lib/api';
import { useConfig, useRecords, useSaveRecord } from './data';
import type { RecordData } from './fields';
import { CalendarView, CardGrid, EntityForm, EntityList, KanbanBoard, MetricsBoard } from './views';

function Body({ entity, view, views }: { entity: Entity; view: View; views: View[] }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const isRecords = entity.storage === 'records';
  const records = useRecords(entity.key, isRecords && view.type !== 'form');
  const save = useSaveRecord(entity.key);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | undefined>();

  if (!isRecords) {
    // Core entities (products, customers, invoices) get their data APIs with the cashier (M4).
    return <Card><EmptyState text={t('renderer.coreSoon')} /></Card>;
  }

  const listView = views.find((v) => v.entity === entity.key && !v.deleted_at && (v.type === 'list' || v.type === 'cards'));

  if (view.type === 'form') {
    return (
      <Card className="p-6">
        <EntityForm
          entity={entity}
          view={view}
          errors={errors}
          busy={save.isPending}
          onSubmit={(data: RecordData) => {
            setErrors({});
            setFormError(undefined);
            save.mutate(
              { data },
              {
                onSuccess: () => navigate(listView ? `/app/${listView.key}` : '/home'),
                onError: (err) => {
                  if (err instanceof ApiError) {
                    setErrors(err.fields);
                    if (Object.keys(err.fields).length === 0) setFormError(err.message);
                  } else setFormError(t('errors.unexpected'));
                },
              },
            );
          }}
        />
        {formError ? <p role="alert" className="mt-4 text-sm text-danger">{formError}</p> : null}
      </Card>
    );
  }

  if (records.isPending) {
    return (
      <div className="flex flex-col gap-2" aria-busy="true">
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
        <Skeleton className="h-10" />
      </div>
    );
  }
  if (records.isError) {
    return (
      <Card>
        <EmptyState text={t('renderer.loadError')} actionLabel={t('renderer.retry')} onAction={() => void records.refetch()} />
      </Card>
    );
  }
  const rows = records.data;
  switch (view.type) {
    case 'list':
      return <EntityList entity={entity} view={view} rows={rows} />;
    case 'cards':
      return <CardGrid entity={entity} view={view} rows={rows} />;
    case 'kanban':
      return (
        <KanbanBoard
          entity={entity}
          view={view}
          rows={rows}
          onMove={(row, stage) => save.mutate({ id: row.id, data: { [view.stage_field ?? '']: stage } })}
        />
      );
    case 'calendar':
      return <CalendarView entity={entity} view={view} rows={rows} />;
    case 'metrics':
      return <MetricsBoard entity={entity} view={view} rows={rows} />;
  }
}

export function ViewPage() {
  const { t } = useTranslation();
  const { viewKey } = useParams();
  const config = useConfig();

  if (config.isPending) {
    return <div className="p-6"><Skeleton className="h-8 w-1/3" /></div>;
  }
  const cfg = config.data?.config;
  const view = cfg?.views.find((v) => v.key === viewKey && !v.deleted_at && !v.hidden);
  const entity = cfg?.entities.find((e) => e.key === view?.entity && !e.deleted_at);
  if (!cfg || !view || !entity) {
    return (
      <main className="p-6">
        <h1 className="sr-only">{t('renderer.notFound')}</h1>
        <Card><EmptyState text={t('renderer.notFound')} /></Card>
      </main>
    );
  }
  const formView = cfg.views.find((v) => v.entity === entity.key && v.type === 'form' && !v.deleted_at && !v.hidden);
  const canAdd = entity.storage === 'records' && formView && view.type !== 'form';

  return (
    <main className="flex flex-col gap-6 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{view.label}</h1>
        {canAdd ? (
          <Link to={`/app/${formView.key}`} className="inline-flex min-h-11 items-center gap-2 rounded-button bg-primary px-4 font-medium text-on-primary hover:bg-primary-pressed">
            <Plus aria-hidden className="size-5" />
            {formView.label}
          </Link>
        ) : null}
      </div>
      <Body entity={entity} view={view} views={cfg.views} />
    </main>
  );
}

