import Stripe from "stripe";

let cached: Stripe | null | undefined;

export function getStripe(): Stripe | null {
  if (cached !== undefined) return cached;
  const key = process.env.STRIPE_SECRET_KEY;
  cached = key ? new Stripe(key) : null;
  return cached;
}

export const PLATFORM_FEE_RATE = 0.15;

/** Platform commission by listing kind: agents 20%, skills and MCP 15%.
 * Every rupee funds hospitals and good work — see the mission page. */
export const COMMISSION_RATES = { agent: 0.2, skill: 0.15, mcp: 0.15 } as const;

export type CommissionKind = keyof typeof COMMISSION_RATES;

export function commissionFor(amountCents: number, kind: CommissionKind = "agent"): number {
  return Math.round(amountCents * (COMMISSION_RATES[kind] ?? PLATFORM_FEE_RATE));
}
