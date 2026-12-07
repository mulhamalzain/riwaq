import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M11.7: transfers between branches. */
export type TransferStatus = 'requested' | 'sent' | 'received' | 'cancelled';

export interface TransferSummary {
  id: string;
  number: number;
  status: TransferStatus;
  from_branch: string;
  to_branch: string;
}

export interface TransferLine {
  product_id: string;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  received_milli: number | null;
  shortage_milli: number | null;
}

export interface Transfer extends TransferSummary {
  cancel_reason: string | null;
  lines: TransferLine[];
}

export const TRANSFER_TONE: Record<TransferStatus, 'info' | 'warning' | 'success' | 'neutral'> = {
  requested: 'info',
  sent: 'warning',
  received: 'success',
  cancelled: 'neutral',
};

export function useTransfers() {
  return useQuery({ queryKey: ['transfers', 'list'], queryFn: () => api<{ items: TransferSummary[] }>('/transfers') });
}

export function useTransfer(id: string) {
  return useQuery({ queryKey: ['transfers', 'one', id], queryFn: () => api<Transfer>(`/transfers/${id}`) });
}
