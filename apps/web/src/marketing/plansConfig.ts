/** Centralized pricing config (PRD 12.1). Editable in one place or fetched from platform settings later. */

export interface PlanSpec {
  key: 'start' | 'growth';
  monthlyHalalas: number;
  extraBranchMonthlyHalalas: number;
  aiEditsPerDay: number;
  productLimit: number | null;
}

export const PRICING_CONFIG = {
  trialDays: 14,
  annualPaidMonths: 10,
  annualFreeMonths: 2,
  plans: [
    {
      key: 'start',
      monthlyHalalas: 14900,
      extraBranchMonthlyHalalas: 7900,
      aiEditsPerDay: 30,
      productLimit: 1000,
    },
    {
      key: 'growth',
      monthlyHalalas: 29900,
      extraBranchMonthlyHalalas: 14900,
      aiEditsPerDay: 200,
      productLimit: null,
    },
  ] satisfies PlanSpec[],
};

export function computePlanTotalHalalas(
  plan: PlanSpec,
  branches: number,
  cycle: 'monthly' | 'annual',
): number {
  const safeBranches = Math.max(1, Math.min(20, Math.floor(branches)));
  const monthly = plan.monthlyHalalas + (safeBranches - 1) * plan.extraBranchMonthlyHalalas;
  return cycle === 'annual' ? monthly * PRICING_CONFIG.annualPaidMonths : monthly;
}
