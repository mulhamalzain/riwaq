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
  /** M11.9: the earliest expiry among batches still in stock. */
  next_expiry: string | null;
}

/** M11.7: a branch may be chosen; without one the server uses the user's first branch. */
export function useStock(branchId = '') {
  return useQuery({
    queryKey: ['stock', 'items', branchId],
    queryFn: () => api<{ items: StockItem[] }>(branchId ? `/stock?branch_id=${branchId}` : '/stock'),
  });
}

export interface Branch {
  id: string;
  name: string;
  address: string | null;
  /** M11.11: working hours (HH:MM) and on/off. */
  opens: string | null;
  closes: string | null;
  active: boolean;
}

export function useBranches() {
  return useQuery({ queryKey: ['branches'], queryFn: () => api<{ items: Branch[] }>('/branches') });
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

/** M11.3: a stock count. Differences and values come from the server. */
export type CountStatus = 'open' | 'submitted' | 'approved' | 'cancelled';

export interface CountLine {
  product_id: string;
  name: string;
  by_weight: boolean;
  expected_milli: number;
  counted_milli: number | null;
  difference_milli: number | null;
  value: number | null;
}

export interface StockCount {
  id: string;
  number: number;
  status: CountStatus;
  full_count: boolean;
  created_at: string;
  lines: CountLine[];
  counted: number;
  total_value: number;
}

export type CountSummary = Omit<StockCount, 'lines' | 'counted' | 'total_value'>;

export function useCounts() {
  return useQuery({ queryKey: ['stock', 'counts'], queryFn: () => api<{ items: CountSummary[] }>('/stock/counts') });
}

export function useCount(id: string) {
  return useQuery({ queryKey: ['stock', 'count', id], queryFn: () => api<StockCount>(`/stock/counts/${id}`) });
}
