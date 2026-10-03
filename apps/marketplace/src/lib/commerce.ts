import { prisma } from "@/lib/db";

export type CouponResolution =
  | { ok: true; code: string; percentOff: number; discountCents: number }
  | { ok: false; error: string };

export async function resolveCoupon(
  rawCode: string | null | undefined,
  agentId: string,
  baseAmountCents: number
): Promise<CouponResolution | null> {
  const code = (rawCode ?? "").trim().toUpperCase();
  if (!code) return null;
  if (baseAmountCents <= 0) return { ok: false, error: "Coupons apply to paid agents only." };

  const coupon = await prisma.coupon.findUnique({ where: { code } });
  if (!coupon || !coupon.active) return { ok: false, error: "That code is not valid." };
  if (coupon.agentId && coupon.agentId !== agentId)
    return { ok: false, error: "That code does not apply to this agent." };
  if (coupon.expiresAt && coupon.expiresAt.getTime() < Date.now())
    return { ok: false, error: "That code has expired." };
  if (coupon.maxUses != null && coupon.uses >= coupon.maxUses)
    return { ok: false, error: "That code has been fully redeemed." };

  const discountCents = Math.floor((baseAmountCents * coupon.percentOff) / 100);
  if (discountCents <= 0) return { ok: false, error: "That code gives no discount." };

  return { ok: true, code: coupon.code, percentOff: coupon.percentOff, discountCents };
}

export async function recordAffiliateConversion(affiliateCode: string | null): Promise<void> {
  if (!affiliateCode) return;
  try {
    await prisma.affiliateLink.update({
      where: { code: affiliateCode },
      data: { conversions: { increment: 1 } },
    });
  } catch {
    /* unknown code — ignore */
  }
}
