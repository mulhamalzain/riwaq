import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M12.3: a gift card and what is left on it (halalas). */
export type GiftCard = {
  id: string;
  code: string;
  amount: number;
  balance: number;
  paid_method: 'cash' | 'card' | 'transfer';
  expires_at: string;
  status: 'active' | 'empty' | 'expired' | 'void';
  created_at: string;
};

/** M12.4: a discount code made by the owner. */
export type CouponRow = {
  id: string;
  code: string;
  kind: 'percent' | 'amount';
  value: number;
  min_order: number;
  max_uses: number | null;
  uses: number;
  expires_on: string | null;
  active: boolean;
};

export function useGiftCards() {
  return useQuery({ queryKey: ['gift-cards'], queryFn: () => api<{ items: GiftCard[] }>('/gift-cards') });
}

export function useCoupons() {
  return useQuery({ queryKey: ['coupons'], queryFn: () => api<{ items: CouponRow[] }>('/coupons') });
}

/** Shown in groups of four so it is easy to read out: «1234 5678 9012». */
export function groupCode(code: string): string {
  return code.replace(/(\d{4})(?=\d)/g, '$1 ');
}
