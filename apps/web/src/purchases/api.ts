import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M11.6: suppliers and purchase orders. Totals and what is owed come from the server. */
export type PurchaseStatus = 'open' | 'partial' | 'received' | 'cancelled';

export interface Supplier {
  id: string;
  name: string;
  phone: string | null;
  owed: number;
}

export interface PurchaseSummary {
  id: string;
  number: number;
  status: PurchaseStatus;
  supplier: string;
  total: number;
  remaining: number;
}

export interface PurchaseLine {
  product_id: string;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  unit_cost: number;
  received_milli: number;
  total: number;
}

export interface PurchaseOrder extends PurchaseSummary {
  supplier_id: string;
  cancel_reason: string | null;
  lines: PurchaseLine[];
  paid: number;
}

export function useSuppliers() {
  return useQuery({ queryKey: ['purchases', 'suppliers'], queryFn: () => api<{ items: Supplier[] }>('/suppliers') });
}

export function usePurchases() {
  return useQuery({ queryKey: ['purchases', 'list'], queryFn: () => api<{ items: PurchaseSummary[] }>('/purchases') });
}

export function usePurchase(id: string) {
  return useQuery({ queryKey: ['purchases', 'order', id], queryFn: () => api<PurchaseOrder>(`/purchases/${id}`) });
}
