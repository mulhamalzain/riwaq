import { Plus } from '@phosphor-icons/react';
import type { Entity, View } from '@riwaq/config-schema';
import { Button, Card, Dialog, EmptyState, ReceiptIllustration, ShelfIllustration, Skeleton, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import {
  editPermission, useCategories, useConfig, useDeleteRecord, useRecords, useRestoreRecord, useSaveRecord, type SaveExtra,
} from './data';
import type { RecordData } from './fields';
import { StarterItems } from './StarterItems';
import { CreditBook } from '../credit/CreditBook';
import { CustomerLoyalty } from '../loyalty/CustomerLoyalty';
import { useQueryClient } from '@tanstack/react-query';
import { CalendarView, CardGrid, EntityForm, EntityList, KanbanBoard, MetricsBoard, liveFields, type Row } from './views';

const PRIMARY_LINK = 'inline-flex min-h-11 items-center gap-2 rounded-button bg-primary px-4 font-medium text-on-primary hover:bg-primary-pressed';
/** Product fields a beginner rarely needs: kept one tap away. */
const PRODUCT_MORE = new Set(['tax_rate', 'sku', 'barcode']);

function useCanEdit(entity: Entity | undefined): boolean {
  const permission = entity ? editPermission(entity) : null;
  return useSession((s) => (permission ? (s.me?.permissions.includes(permission) ?? false) : false));
}

/** Form layout: the entity's own form screen if there is one; otherwise all its fields. */
function formLayout(entity: Entity, views: View[], moreLabel: string): View {
  const own = views.find((v) => v.entity === entity.key && v.type === 'form' && !v.deleted_at && !v.hidden);
  if (own) return own;
  const keys = liveFields(entity).map((f) => f.key);
  const more = entity.key === 'product' ? keys.filter((k) => PRODUCT_MORE.has(k)) : [];
  const main = keys.filter((k) => !more.includes(k));
  const sections = [{ key: 'main', label: entity.label, fields: main }];
  if (more.length) sections.push({ key: 'more', label: moreLabel, fields: more });
  return { key: 'auto_form', label: entity.label, type: 'form', entity: entity.key, sections: sections as View['sections'] };
}

/** Add or edit one item of any entity. */
function RecordForm({ entity, view, views, row }: { entity: Entity; view: View; views: View[]; row?: Row }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const save = useSaveRecord(entity);
  const remove = useDeleteRecord(entity);
  const categories = useCategories(entity.key === 'product');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | undefined>();
  const [category, setCategory] = useState(row?.category ?? '');
  const [available, setAvailable] = useState(row?.available ?? true);
  const [byWeight, setByWeight] = useState(row?.by_weight ?? false);
  const sellsGoods = useSession((s) => s.me?.profile.kind !== 'service');
  const isProduct = entity.key === 'product';
  const back = `/app/${view.key}`;

  function fail(err: unknown) {
    if (err instanceof ApiError) {
      setErrors(err.fields);
      if (Object.keys(err.fields).length === 0) setFormError(err.message);
    } else setFormError(t('errors.unexpected'));
  }

  const extra = isProduct ? (
    <div className="grid gap-4 sm:grid-cols-2">
      <TextField label={t('renderer.category')} hint={t('renderer.categoryHint')} value={category} maxLength={80} list="product-categories"
        onChange={(e) => setCategory(e.target.value)} />
      <datalist id="product-categories">
        {categories.map((c) => <option key={c} value={c} />)}
      </datalist>
      {row ? (
        <label className="inline-flex min-h-11 items-center gap-3 text-text">
          <input type="checkbox" className="size-5 accent-primary" checked={available} onChange={(e) => setAvailable(e.target.checked)} />
          {t('renderer.available')}
        </label>
      ) : null}
      {sellsGoods ? (
        <label className="inline-flex min-h-11 items-center gap-3 text-text">
          <input type="checkbox" className="size-5 accent-primary" checked={byWeight} onChange={(e) => setByWeight(e.target.checked)} />
          {t('renderer.byWeight')}
        </label>
      ) : null}
    </div>
  ) : null;

  return (
    <>
    <Card className="flex flex-col gap-6 p-4 md:p-6">
      <EntityForm
        entity={entity}
        view={formLayout(entity, views, t('renderer.moreFields'))}
        collapsed={['more']}
        extra={extra}
        initial={row?.data}
        errors={errors}
        busy={save.isPending}
        onSubmit={(values: RecordData) => {
          // Only fields that still exist: an item may hold values of fields removed in the designer.
          const keys = new Set(liveFields(entity).map((f) => f.key));
          const data = Object.fromEntries(Object.entries(values).filter(([k]) => keys.has(k)));
          setErrors({});
          setFormError(undefined);
          const more: SaveExtra = isProduct
            ? { category: category.trim() || null, ...(row ? { available } : {}), ...(sellsGoods ? { by_weight: byWeight } : {}) }
            : {};
          save.mutate({ id: row?.id, data, extra: more }, { onSuccess: () => navigate(back), onError: fail });
        }}
      />
      {formError ? <p role="alert" className="text-sm text-danger">{formError}</p> : null}
      {row ? (
        <div className="border-t border-border pt-4">
          <Dialog
            trigger={<Button variant="ghost">{t('renderer.delete')}</Button>}
            title={t('renderer.deleteConfirm')}
            description={t('renderer.deleteHint')}
            confirmLabel={t('renderer.delete')}
            cancelLabel={t('renderer.cancel')}
            tone="danger"
            onConfirm={async () => {
              try {
                await remove.mutateAsync(row.id);
                navigate(back, { state: { deleted: row.id } });
              } catch (err) {
                fail(err);
              }
            }}
          />
        </div>
      ) : null}
    </Card>
    {/* M9.5c: what this customer owes, payments and the statement. */}
    {entity.key === 'customer' && row ? <CreditBook customerId={row.id} /> : null}
    {/* M12.1: their loyalty points. */}
    {entity.key === 'customer' && row ? <CustomerLoyalty customerId={row.id} /> : null}
    </>
  );
}

function Body({ entity, view, canEdit, addPath, addLabel }: { entity: Entity; view: View; canEdit: boolean; addPath: string; addLabel: string }) {
  const { t } = useTranslation();
  const openPos = () => navigate('/pos');
  const canSell = useSession((s) => s.me?.permissions.includes('pos.sell') ?? false);
  const navigate = useNavigate();
  const records = useRecords(entity, true);
  const save = useSaveRecord(entity);
  // M9.2: «أُرسلت الرسالة إلى العميل.» after a move into the ready stage.
  const [notice, setNotice] = useState<string>();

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
    const denied = records.error instanceof ApiError && records.error.status === 403;
    return (
      <Card>
        {denied
          ? <EmptyState text={records.error.message} />
          : <EmptyState text={t('renderer.loadError')} actionLabel={t('renderer.retry')} onAction={() => void records.refetch()} />}
      </Card>
    );
  }
  const rows = records.data;
  if (rows.length === 0 && (view.type === 'list' || view.type === 'cards')) {
    // Never a dead end: the empty screen says what to do next.
    return (
      <Card>
        {canEdit
          ? (
            <>
              <EmptyState illustration={<ShelfIllustration />} text={t(entity.key === 'customer' ? 'renderer.noCustomers' : 'renderer.noItems')} actionLabel={addLabel} onAction={() => navigate(addPath)} />
              {entity.key === 'product' ? <StarterItems /> : null}
            </>
          )
          : entity.key === 'invoice'
            ? <EmptyState illustration={<ReceiptIllustration />} text={t('renderer.noInvoices')} {...(canSell ? { actionLabel: t('home.openPos'), onAction: openPos } : {})} />
            : <EmptyState illustration={<ShelfIllustration />} text={t('renderer.noItems')} />}
      </Card>
    );
  }
  const hrefFor = canEdit ? (row: Row) => `/app/${view.key}/${row.id}` : undefined;
  switch (view.type) {
    case 'list':
      return <EntityList entity={entity} view={view} rows={rows} hrefFor={hrefFor} />;
    case 'cards':
      return <CardGrid entity={entity} view={view} rows={rows} hrefFor={hrefFor} />;
    case 'kanban':
      return (
        <>
        <p role="status" className={notice ? 'text-text' : 'sr-only'}>
          {notice === 'sent' ? t('renderer.messageSent') : notice === 'failed' ? t('renderer.messageFailed') : ''}
        </p>
        <KanbanBoard
          entity={entity}
          view={view}
          rows={rows}
          hrefFor={hrefFor}
          onMove={(row, stage) => {
            setNotice(undefined);
            save.mutate(
              { id: row.id, data: { [view.stage_field ?? '']: stage } },
              { onSuccess: (res) => setNotice((res as { message?: string | null }).message ?? undefined) },
            );
          }}
        />
        </>
      );
    case 'calendar':
      return <CalendarView entity={entity} view={view} rows={rows} hrefFor={hrefFor} />;
    case 'metrics':
      return <MetricsBoard entity={entity} view={view} rows={rows} />;
    case 'form':
      return null;
  }
}

/** «حُذف» with «تراجع»: the item can be restored for 30 days; here right away. */
function DeletedNotice({ entity }: { entity: Entity }) {
  const { t } = useTranslation();
  const location = useLocation();
  const navigate = useNavigate();
  const restore = useRestoreRecord(entity);
  const id = (location.state as { deleted?: string } | null)?.deleted;
  if (!id) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-3">
      <p role="status" className="text-text">{t('renderer.deleted')}</p>
      <Button variant="secondary" loading={restore.isPending}
        onClick={() => restore.mutate(id, { onSuccess: () => navigate(location.pathname, { replace: true, state: null }) })}>
        {t('renderer.undo')}
      </Button>
    </div>
  );
}

/** M9.8a (PRD 11.1): «حذف كل المنتجات النموذجية» in one tap, with «تراجع». */
function SamplesBar({ entity }: { entity: Entity }) {
  const { t } = useTranslation();
  const records = useRecords(entity, true);
  const restore = useRestoreRecord(entity);
  const client = useQueryClient();
  const [deleted, setDeleted] = useState<string[]>([]);
  const items = entity.label_plural;
  const hasSamples = (records.data ?? []).some((r) => r.is_sample);

  async function removeAll() {
    const res = await api<{ deleted: number; ids: string[] }>('/products/delete-samples', { method: 'POST' });
    setDeleted(res.ids);
    await client.invalidateQueries({ queryKey: ['records'] });
  }

  async function undo() {
    await Promise.all(deleted.map((id) => restore.mutateAsync(id)));
    setDeleted([]);
  }

  if (deleted.length) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface p-3">
        <p role="status" className="text-text wrap-break-word">{t('renderer.samplesDeleted', { count: deleted.length, items })}</p>
        <Button variant="secondary" loading={restore.isPending} onClick={() => void undo()}>{t('renderer.undo')}</Button>
      </div>
    );
  }
  if (!hasSamples) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-text-muted wrap-break-word">{t('renderer.samplesNote', { items })}</p>
      <Dialog trigger={<Button variant="ghost">{t('renderer.deleteSamples', { items })}</Button>}
        title={t('renderer.deleteSamplesConfirm', { items })} description={t('renderer.deleteSamplesHint')}
        confirmLabel={t('renderer.delete')} cancelLabel={t('actions.cancel')} tone="danger" onConfirm={removeAll} />
    </div>
  );
}

function EditScreen({ entity, view, views, recordId }: { entity: Entity; view: View; views: View[]; recordId: string }) {
  const { t } = useTranslation();
  const records = useRecords(entity, true);
  if (records.isPending) return <Skeleton className="h-60" />;
  const row = records.data?.find((r) => r.id === recordId);
  if (!row) return <Card><EmptyState text={t('renderer.itemNotFound')} /></Card>;
  return <RecordForm key={row.id} entity={entity} view={view} views={views} row={row} />;
}

export function ViewPage() {
  const { t } = useTranslation();
  const { viewKey, recordId } = useParams();
  const navigate = useNavigate();
  const config = useConfig();
  const cfg = config.data?.config;
  const view = cfg?.views.find((v) => v.key === viewKey && !v.deleted_at && !v.hidden);
  const entity = cfg?.entities.find((e) => e.key === view?.entity && !e.deleted_at);
  const canEdit = useCanEdit(entity);

  if (config.isPending) {
    return <div className="p-6"><Skeleton className="h-8 w-1/3" /></div>;
  }
  if (!cfg || !view || !entity) {
    return (
      <main className="p-6">
        <h1 className="sr-only">{t('renderer.notFound')}</h1>
        <Card><EmptyState text={t('renderer.notFound')} actionLabel={t('renderer.backHome')} onAction={() => navigate('/home')} /></Card>
      </main>
    );
  }
  const isForm = view.type === 'form';
  const isNew = recordId === 'new';
  const listView = cfg.views.find((v) => v.entity === entity.key && !v.deleted_at && !v.hidden && v.type !== 'form' && v.type !== 'metrics');
  const formView = cfg.views.find((v) => v.entity === entity.key && v.type === 'form' && !v.deleted_at && !v.hidden);
  const addLabel = formView?.label ?? t('renderer.addNamed', { name: entity.label });
  const addPath = `/app/${view.key}/new`;
  const title = isNew ? addLabel : recordId ? t('renderer.editNamed', { name: entity.label }) : view.label;

  return (
    <main className="flex flex-col gap-6 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{title}</h1>
        {recordId ? (
          <Link to={`/app/${view.key}`} className="inline-flex min-h-11 items-center text-primary underline">
            {t('renderer.backTo', { name: view.label })}
          </Link>
        ) : canEdit && !isForm ? (
          <div className="flex flex-wrap items-center gap-3">
            {view.call_screen ? (
              <Link to={`/call/${view.key}`} target="_blank" className="inline-flex min-h-11 items-center text-primary underline">
                {t('renderer.callScreen')}
              </Link>
            ) : null}
            <Link to={addPath} className={PRIMARY_LINK}>
              <Plus aria-hidden className="size-5" />
              {addLabel}
            </Link>
          </div>
        ) : null}
      </div>
      {recordId ? (
        !canEdit ? <Card><EmptyState text={t('renderer.noPermission')} /></Card>
          : isNew ? <RecordForm entity={entity} view={isForm ? (listView ?? view) : view} views={cfg.views} />
            : <EditScreen entity={entity} view={view} views={cfg.views} recordId={recordId} />
      ) : isForm ? (
        canEdit ? <RecordForm entity={entity} view={listView ?? view} views={cfg.views} /> : <Card><EmptyState text={t('renderer.noPermission')} /></Card>
      ) : (
        <>
          <DeletedNotice entity={entity} />
          {entity.key === 'product' && canEdit && view.type === 'list' ? <SamplesBar entity={entity} /> : null}
          <Body entity={entity} view={view} canEdit={canEdit} addPath={addPath} addLabel={addLabel} />
        </>
      )}
    </main>
  );
}
