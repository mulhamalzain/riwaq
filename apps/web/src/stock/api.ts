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
  /** M11.2: cost per piece, or per kilo when sold by weight (halalas); null when not set. */
  cost: number | null;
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

/** M11.2: waste of the last 30 days, valued at the cost it had when recorded. */
export interface WasteEntry {
  id: string;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  reason: string;
  value: number | null;
  at: string;
}

export function useWaste() {
  return useQuery({
    queryKey: ['stock', 'waste'],
    queryFn: () => api<{ items: WasteEntry[]; total_value: number; without_cost: number }>('/stock/waste'),
  });
}
