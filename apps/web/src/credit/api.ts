import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M9.5c: the credit book («دفتر الآجل») of one customer, built by the server. */
export interface CreditLine {
  id: string;
  at: string;
  kind: 'sale' | 'payment' | 'refund';
  method: 'cash' | 'card' | 'transfer' | null;
  debit: number;
  credit: number;
  balance: number;
}

export interface Statement {
  customer: { name: string; phone: string | null };
  balance: number;
  lines: CreditLine[];
}

export interface CustomerOption { id: string; data: { name: string }; balance: number }

export function useStatement(customerId: string) {
  return useQuery({ queryKey: ['statement', customerId], queryFn: () => api<Statement>(`/data/customers/${customerId}/statement`) });
}

export function useCustomerOptions(enabled: boolean) {
  return useQuery({
    queryKey: ['customer-options'],
    queryFn: () => api<{ items: CustomerOption[] }>('/data/customers'),
    enabled,
  });
}

export function useRefreshCredit() {
  const client = useQueryClient();
  return (customerId: string) =>
    Promise.all([
      client.invalidateQueries({ queryKey: ['statement', customerId] }),
      client.invalidateQueries({ queryKey: ['customer-options'] }),
    ]);
}
