import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';

/** M11.4: what a dish is made of. Costs come from the server (halalas). */
export type Unit = 'g' | 'kg' | 'ml' | 'l' | 'piece';
export const WEIGHT_UNITS: Unit[] = ['g', 'kg', 'ml', 'l'];

export interface RecipeLine {
  ingredient_id: string;
  name: string;
  qty_milli: number;
  unit: Unit;
  cost: number | null;
}

export interface Recipe {
  product_id: string;
  name: string;
  price: number;
  /** M11.5: made ahead in batches. */
  batch: boolean;
  lines: RecipeLine[];
  cost: number;
  without_cost: number;
}

export interface RecipeSummary {
  product_id: string;
  name: string;
  price: number;
  lines: number;
  batch: boolean;
  cost: number | null;
}

export function useRecipes() {
  return useQuery({ queryKey: ['recipes'], queryFn: () => api<{ items: RecipeSummary[] }>('/recipes') });
}

export function useRecipe(productId: string) {
  return useQuery({ queryKey: ['recipes', productId], queryFn: () => api<Recipe>(`/recipes/${productId}`) });
}

/** M11.5: the latest production batches. */
export interface Batch {
  id: string;
  number: number;
  name: string;
  by_weight: boolean;
  qty_milli: number;
  cost: number | null;
  at: string;
}

export function useProduction() {
  return useQuery({ queryKey: ['recipes', 'production'], queryFn: () => api<{ items: Batch[] }>('/production') });
}
