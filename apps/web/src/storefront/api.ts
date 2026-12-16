import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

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

export function useStorefrontSettings() {
  return useQuery({
    queryKey: ['storefront', 'settings'],
    queryFn: () => api<StorefrontSettings>('/storefront/settings'),
  });
}
