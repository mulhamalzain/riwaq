import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M12.1: the shop's points program (off until the owner turns it on). */
export type Program = {
  enabled: boolean;
  points_per_riyal: number;
  /** What one point is worth, in halalas. */
  point_value: number;
  expiry_days: number | null;
  /** M12.2: how many stamp cards are working (the till then asks for the customer). */
  stamp_cards?: number;
};

export type CustomerPoints = {
  enabled: boolean;
  balance: number;
  /** What the balance pays, in halalas. */
  value: number;
  point_value: number;
  next_expiry: string | null;
  /** M12.2: the customer's progress on each working stamp card. */
  cards: { id: string; name: string; stamps: number; needed: number; ready: boolean; product_id: string | null; category_id: string | null }[];
};

export type StampCard = {
  id: string;
  name: string;
  product_id: string | null;
  category_id: string | null;
  stamps_needed: number;
  active: boolean;
};

export function useStampCards() {
  return useQuery({ queryKey: ['loyalty', 'cards'], queryFn: () => api<{ items: StampCard[] }>('/loyalty/rewards') });
}

export function useLoyalty(enabled = true) {
  return useQuery({ queryKey: ['loyalty'], queryFn: () => api<Program>('/loyalty'), enabled });
}

export function useCustomerPoints(customerId: string) {
  return useQuery({
    queryKey: ['loyalty', 'customer', customerId],
    queryFn: () => api<CustomerPoints>(`/data/customers/${customerId}/loyalty`),
    enabled: customerId !== '',
  });
}
