import type { TenantConfig } from '@riwaq/config-schema';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import type { RecordData } from './fields';
import type { Row } from './views';

export interface PublishedConfig {
  version: number;
  config: TenantConfig;
}

export function useConfig() {
  return useQuery({ queryKey: ['config'], queryFn: () => api<PublishedConfig>('/config'), staleTime: 60_000 });
}

interface RecordsPage {
  items: { id: string; data: RecordData }[];
  next_cursor: string | null;
}

/** Records of a custom entity. Core entities (storage=core) get their own APIs in M4+. */
export function useRecords(entity: string, enabled: boolean) {
  return useQuery({
    queryKey: ['records', entity],
    enabled,
    queryFn: async (): Promise<Row[]> => {
      const rows: Row[] = [];
      let cursor: string | null = null;
      // Views render whole small collections; pagination is kept for large ones.
      for (let page = 0; page < 20; page++) {
        const res: RecordsPage = await api<RecordsPage>(
          `/records/${entity}?limit=100${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`,
        );
        rows.push(...res.items.map((i) => ({ id: i.id, data: i.data })));
        cursor = res.next_cursor;
        if (!cursor) break;
      }
      return rows;
    },
  });
}

export function useSaveRecord(entity: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id?: string; data: RecordData }) =>
      id
        ? api<{ id: string }>(`/records/${entity}/${id}`, { method: 'PATCH', body: { data } })
        : api<{ id: string }>(`/records/${entity}`, { method: 'POST', body: { data } }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['records', entity] }),
  });
}
