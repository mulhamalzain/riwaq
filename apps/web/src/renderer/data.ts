import type { Entity, TenantConfig } from '@riwaq/config-schema';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useSession } from '../lib/session';
import { cached } from '../offline/outbox';
import type { RecordData } from './fields';
import type { Row } from './views';

export interface PublishedConfig {
  version: number;
  config: TenantConfig;
}

export function useConfig() {
  const tenant = useSession((s) => s.me?.tenant.id ?? '');
  return useQuery({
    queryKey: ['config'],
    queryFn: () => cached(`config:${tenant}`, () => api<PublishedConfig>('/config')),
    staleTime: 60_000,
    networkMode: 'always',
  });
}

/** What this shop calls the things it sells: «منتج/المنتجات» or «خدمة/الخدمات» (its own labels). */
export function useItemWords(): { item: string; items: string } {
  const product = useConfig().data?.config.entities.find((e) => e.key === 'product');
  return { item: product?.label ?? '', items: (product?.label_plural ?? '').replace(/^ال/, '') };
}

interface RecordsPage {
  items: { id: string; data: RecordData; category?: string | null; available?: boolean; by_weight?: boolean; is_sample?: boolean }[];
  next_cursor?: string | null;
}

/** Product-only values that are not designer fields. */
export interface SaveExtra {
  category?: string | null;
  available?: boolean;
  /** M9.5a: price per kilo, sold by weight at the cashier. */
  by_weight?: boolean;
}

/** Where an entity's data lives: core entities have their own tables and routes (UX-1.1). */
function base(entity: Entity): string {
  return entity.storage === 'core' ? `/data/${entity.key}s` : `/records/${entity.key}`;
}

/** Permission needed to add or change an entity's items; null when it is read-only (invoices). */
export function editPermission(entity: Entity): string | null {
  if (entity.storage !== 'core') return 'records.edit';
  if (entity.key === 'product') return 'catalog.edit';
  if (entity.key === 'customer') return 'customers.edit';
  return null;
}

export function useRecords(entity: Entity, enabled: boolean, refetchInterval?: number) {
  return useQuery({
    queryKey: ['records', entity.key],
    enabled,
    refetchInterval,
    queryFn: async (): Promise<Row[]> => {
      const rows: Row[] = [];
      let cursor: string | null = null;
      // Views render whole small collections; pagination is kept for large ones.
      for (let page = 0; page < 20; page++) {
        const query: string = entity.storage === 'core' ? '' : `?limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`;
        const res: RecordsPage = await api<RecordsPage>(`${base(entity)}${query}`);
        rows.push(...res.items);
        cursor = res.next_cursor ?? null;
        if (!cursor) break;
      }
      return rows;
    },
  });
}

/** Names of the product categories in use (suggestions while typing). */
export function useCategories(enabled: boolean): string[] {
  const q = useQuery({
    queryKey: ['records', 'product', 'categories'],
    enabled,
    queryFn: () => api<{ categories: string[] }>('/data/products'),
  });
  return q.data?.categories ?? [];
}

function useRefresh(entity: Entity) {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['records', entity.key] }),
      // The cashier sells products: it must see the change at once.
      ...(entity.key === 'product' ? [client.invalidateQueries({ queryKey: ['catalog'] }), client.invalidateQueries({ queryKey: ['home-metrics'] })] : []),
    ]);
}

export function useSaveRecord(entity: Entity) {
  const refresh = useRefresh(entity);
  return useMutation({
    mutationFn: ({ id, data, extra = {} }: { id?: string; data: RecordData; extra?: SaveExtra }) =>
      id
        ? api<{ id: string }>(`${base(entity)}/${id}`, { method: 'PATCH', body: { data, ...extra } })
        : api<{ id: string }>(base(entity), { method: 'POST', body: { data, ...extra } }),
    onSuccess: refresh,
  });
}

export function useDeleteRecord(entity: Entity) {
  const refresh = useRefresh(entity);
  return useMutation({
    mutationFn: (id: string) => api<void>(`${base(entity)}/${id}`, { method: 'DELETE' }),
    onSuccess: refresh,
  });
}

export function useRestoreRecord(entity: Entity) {
  const refresh = useRefresh(entity);
  return useMutation({
    mutationFn: (id: string) => api<{ id: string }>(`${base(entity)}/${id}/restore`, { method: 'POST' }),
    onSuccess: refresh,
  });
}
