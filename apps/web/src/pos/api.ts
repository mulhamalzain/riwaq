import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useSession } from '../lib/session';
import { cached } from '../offline/outbox';

export interface Product {
  id: string;
  /** Uploaded image id (media). */
  image?: string | null;
  name: string;
  price: number;
  tax_bp: number;
  kind: 'item' | 'service' | 'weighed';
  category_id: string | null;
  available: boolean;
  barcode: string | null;
}

export interface Catalog {
  categories: { id: string; name: string }[];
  products: Product[];
  prices_include_vat: boolean;
}

export interface Shift {
  id: string;
  branch_id: string;
  status: 'open' | 'closed';
  opening_float: number;
  opened_at: string;
}

export interface InvoiceLine {
  name: string;
  unit_price: number;
  qty_milli: number;
  discount: number;
  net: number;
  vat: number;
  gross: number;
}

export interface Invoice {
  id: string;
  kind: 'simplified' | 'credit_note';
  number: string;
  issued_at: string;
  seller: { name: string; vat_number: string | null; cr_number: string | null; branch: string; address: string | null };
  lines: InvoiceLine[];
  net: number;
  vat: number;
  gross: number;
  original_invoice_id: string | null;
  reason: string | null;
  zatca: { status: string; icv: number | null; qr_svg: string | null } | null;
}

export interface Sale {
  id: string;
  status: 'completed' | 'partially_refunded' | 'refunded';
  net: number;
  vat: number;
  gross: number;
  items: { id: string; name: string; qty_milli: number; refunded_qty_milli: number; gross: number }[];
  payments: { method: 'cash' | 'card' | 'transfer' | 'credit' | 'points' | 'gift_card'; amount: number; tendered: number | null; change: number | null }[];
  /** M12.5: who the sale was for (the refund screen then offers «نقاط»). */
  customer_id?: string | null;
  invoice: Invoice;
  /** M7.7b: QR of the owner's review link, when set in the designer. */
  review_qr_svg?: string;
}

export interface ShiftReport {
  id: string;
  status: 'open' | 'closed';
  opening_float: number;
  sales_count: number;
  sales_gross: number;
  by_method: Record<string, number>;
  cash_in: number;
  cash_out: number;
  cash_refunds: number;
  expected_cash: number;
  counted_cash: number | null;
  variance: number | null;
  opened_at: string;
  closed_at: string | null;
}

export function useCatalog() {
  const tenant = useSession((s) => s.me?.tenant.id ?? '');
  return useQuery({
    queryKey: ['catalog'],
    queryFn: () => cached(`catalog:${tenant}`, () => api<Catalog>('/catalog')),
    staleTime: 60_000,
    networkMode: 'always',
  });
}

export function useCurrentShift() {
  const tenant = useSession((s) => s.me?.tenant.id ?? '');
  return useQuery({
    queryKey: ['shift'],
    queryFn: () => cached(`shift:${tenant}`, () => api<{ shift: Shift | null }>('/shifts/current')),
    networkMode: 'always',
  });
}

export function useRefreshPos() {
  const client = useQueryClient();
  return () => Promise.all([client.invalidateQueries({ queryKey: ['shift'] }), client.invalidateQueries({ queryKey: ['catalog'] })]);
}
