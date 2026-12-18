import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import type { LivePromotion } from '../pos/promotions';

export interface TableQrRow {
  id: string;
  name: string;
  url?: string;
  qr_svg: string;
}

export interface StorefrontSettings {
  slug: string;
  enabled: boolean;
  opens: string | null;
  closes: string | null;
  cutoff_minutes: number;
  eastern_digits: boolean;
  welcome_note: string;
  bookings_enabled?: boolean;
  booking_slot_minutes?: number;
  booking_advance_days?: number;
  curbside_enabled?: boolean;
  prayer_pause_enabled?: boolean;
  prayer_city?: string;
  prayer_pause_minutes?: number;
  ramadan_mode_enabled?: boolean;
  ramadan_opens?: string | null;
  ramadan_closes?: string | null;
  brand_color: string;
  url?: string;
  qr_svg: string;
  tables: TableQrRow[];
}

export interface PublicShop {
  slug: string;
  name: string;
  business_type: string;
  business_type_name: string;
  brand_color: string;
  has_logo: boolean;
  logo_url: string | null;
  prices_include_vat: boolean;
  eastern_digits: boolean;
  welcome_note: string;
  opens: string | null;
  closes: string | null;
  cutoff_minutes: number;
  open_now: boolean;
  accepting_orders: boolean;
  prayer_paused?: boolean;
  pause_reason?: string | null;
  reopens_at?: string | null;
  ramadan_mode_enabled?: boolean;
  curbside_enabled?: boolean;
  item_singular: string;
  item_plural: string;
}

export interface PublicCategory {
  id: string;
  name: string;
}

export interface PublicProductDetail {
  key: string;
  label: string;
  value: string;
}

export interface PublicProduct {
  id: string;
  category_id: string | null;
  name: string;
  kind: string;
  price: number;
  tax_bp: number;
  image_url: string | null;
  details: PublicProductDetail[];
}

export interface DeliveryZone {
  id: string;
  name: string;
  fee_halalas: number;
  min_order_halalas: number;
  active?: boolean;
}

export interface PublicStorefront {
  shop: PublicShop;
  categories: PublicCategory[];
  products: PublicProduct[];
  promotions: LivePromotion[];
  delivery_zones?: DeliveryZone[];
  table: { id: string; name: string } | null;
}

export function useStorefrontSettings() {
  return useQuery({
    queryKey: ['storefront', 'settings'],
    queryFn: () => api<StorefrontSettings>('/storefront/settings'),
  });
}

export function usePublicStorefront(slug: string, tableId: string | null) {
  const qs = tableId ? `?table=${encodeURIComponent(tableId)}` : '';
  return useQuery({
    queryKey: ['storefront', 'public', slug, tableId],
    queryFn: () => api<PublicStorefront>(`/storefront/public/${encodeURIComponent(slug)}${qs}`),
    enabled: Boolean(slug),
    retry: false,
  });
}

export type OnlineOrderStatus = 'new' | 'accepted' | 'preparing' | 'ready' | 'completed' | 'rejected';

export interface OnlineOrderItem {
  product_id: string;
  name: string;
  qty: number;
  unit_price: number;
  net: number;
  vat: number;
  gross: number;
  note: string;
}

export interface OnlineOrder {
  id: string;
  order_number: number;
  status: OnlineOrderStatus;
  fulfillment: 'pickup' | 'table' | 'delivery' | 'curbside';
  table_name: string | null;
  delivery_zone_name?: string | null;
  delivery_address?: string;
  delivery_fee_halalas?: number;
  car_plate?: string;
  car_color?: string;
  prep_minutes: number | null;
  reject_reason: string;
  note: string;
  net: number;
  vat: number;
  gross: number;
  items: OnlineOrderItem[];
  created_at: string;
  customer_name?: string;
  customer_phone?: string;
}

export function useOnlineOrders() {
  return useQuery({
    queryKey: ['storefront', 'orders'],
    queryFn: () => api<{ items: OnlineOrder[] }>('/storefront/orders'),
    refetchInterval: 10_000,
  });
}

export function useTrackOrder(slug: string, orderNumber: string) {
  return useQuery({
    queryKey: ['storefront', 'track', slug, orderNumber],
    queryFn: () =>
      api<OnlineOrder>(`/storefront/public/${encodeURIComponent(slug)}/orders/${encodeURIComponent(orderNumber)}`),
    enabled: Boolean(slug) && /^\d+$/.test(orderNumber),
    refetchInterval: (query) => {
      const st = query.state.data?.status;
      return st === 'completed' || st === 'rejected' ? false : 5_000;
    },
    retry: false,
  });
}

export interface TableBillItem {
  id: string;
  name: string;
  qty_milli: number;
  unit_price: number;
  gross: number;
  paid: boolean;
}

export interface TableBill {
  has_open_bill: boolean;
  table_id: string;
  table_name: string;
  ticket_number?: number;
  items: TableBillItem[];
  subtotal: number;
  vat: number;
  total: number;
  paid_amount: number;
  due: number;
  eastern_digits: boolean;
  brand_color: string;
}

export interface TablePaymentReceipt {
  payment_id?: string;
  receipt_number: string;
  table_name: string;
  amount_halalas: number;
  tip_halalas: number;
  total_paid_halalas: number;
  remaining_due: number;
  ticket_closed: boolean;
  created_at: string;
}

export function useTableBill(slug: string, tableId: string | null) {
  return useQuery({
    queryKey: ['storefront', 'table-bill', slug, tableId],
    queryFn: () =>
      api<TableBill>(`/public/s/${encodeURIComponent(slug)}/tables/${encodeURIComponent(tableId ?? '')}/bill`),
    enabled: Boolean(slug) && Boolean(tableId),
    retry: false,
  });
}
