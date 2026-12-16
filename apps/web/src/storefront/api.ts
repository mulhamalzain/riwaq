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

export interface PublicStorefront {
  shop: PublicShop;
  categories: PublicCategory[];
  products: PublicProduct[];
  promotions: LivePromotion[];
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
