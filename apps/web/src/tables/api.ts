import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M10.1: tables and open tickets (dine-in orders not paid yet). The server computes amounts. */
export type TableStatus = 'free' | 'busy' | 'bill';

export interface DiningTable {
  id: string;
  name: string;
  seats: number;
  section: string | null;
  status: TableStatus;
  ticket_id: string | null;
  /** M10.7: place on the section's plan (12 columns x 8 rows), shape, minutes seated. */
  shape: 'square' | 'round' | 'rect';
  x: number;
  y: number;
  seated_minutes: number | null;
}

export interface TicketItem {
  id: string;
  name: string;
  qty_milli: number;
  note: string | null;
  round: number;
  kitchen_status: 'new' | 'preparing' | 'ready' | 'served';
  gross: number;
  paid: boolean;
}

export interface Ticket {
  id: string;
  number: number;
  status: 'open' | 'paid' | 'void';
  table_id: string | null;
  table_name: string | null;
  bill_requested: boolean;
  items: TicketItem[];
  total: number;
  due: number;
}

export function useTables(enabled = true) {
  return useQuery({ queryKey: ['tables'], queryFn: () => api<{ items: DiningTable[] }>('/tables'), enabled });
}

export function useTicket(id: string | null) {
  return useQuery({ queryKey: ['ticket', id], queryFn: () => api<Ticket>(`/tickets/${id}`), enabled: !!id });
}

export function useRefreshTables() {
  const client = useQueryClient();
  return () => Promise.all([
    client.invalidateQueries({ queryKey: ['tables'] }),
    client.invalidateQueries({ queryKey: ['ticket'] }),
  ]);
}
