import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M12.1: the shop's points program (off until the owner turns it on). */
export type Program = {
  enabled: boolean;
  points_per_riyal: number;
  /** What one point is worth, in halalas. */
  point_value: number;
  expiry_days: number | null;
};

export type CustomerPoints = {
  enabled: boolean;
  balance: number;
  /** What the balance pays, in halalas. */
  value: number;
  point_value: number;
  next_expiry: string | null;
};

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
