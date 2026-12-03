import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M11.1: balance per product in the current branch; the server computes everything. */
export interface StockItem {
  product_id: string;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  /** The product's own level, or null when it uses the shop default. */
  low_stock_milli: number | null;
  level_milli: number;
  low: boolean;
  negative: boolean;
}

export function useStock() {
  return useQuery({ queryKey: ['stock'], queryFn: () => api<{ items: StockItem[] }>('/stock') });
}

export function useRefreshStock() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: ['stock'] });
}
