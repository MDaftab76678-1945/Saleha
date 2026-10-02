"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { getStripe, commissionFor } from "@/lib/stripe";
import { completePurchase } from "@/lib/purchases";
import { resolveCoupon } from "@/lib/commerce";

function appUrl(): string {
  return process.env.APP_URL ?? "http://localhost:3000";
}

export type CheckoutState = { error?: string };

export async function startCheckoutAction(agentSlug: string, formData?: FormData): Promise<void> {
  const user = await requireUser(`/checkout/${agentSlug}`);

  const agent = await prisma.agent.findUnique({ where: { slug: agentSlug } });
  if (!agent || agent.status !== "PUBLISHED") redirect("/browse");

  const existing = await prisma.purchase.findFirst({
    where: { agentId: agent.id, buyerId: user.sub, status: { in: ["COMPLETED", "PENDING"] } },
    orderBy: { createdAt: "desc" },
  });
  if (existing?.status === "COMPLETED") redirect("/dashboard/purchases");

  const baseCents = agent.pricing === "FREE" ? 0 : agent.priceCents ?? 0;

  const coupon = await resolveCoupon(
    formData?.get("coupon") as string | null,
    agent.id,
    baseCents
  );
  const amountCents =
    coupon && coupon.ok ? Math.max(1, baseCents - coupon.discountCents) : baseCents;
  const discountCents = coupon && coupon.ok ? coupon.discountCents : 0;
  const commissionCents = commissionFor(amountCents, "agent");

  const jar = await cookies();
  const refCode = jar.get("saleha_ref")?.value ?? null;
  const affiliate = refCode
    ? await prisma.affiliateLink.findFirst({ where: { code: refCode, agentId: agent.id } })
    : null;

  if (amountCents === 0) {
    const purchase = existing ?? (await prisma.purchase.create({
      data: {
        amountCents: 0,
        commissionCents: 0,
        status: "PENDING",
        buyerId: user.sub,
        agentId: agent.id,
        ...(coupon?.ok ? { couponCode: coupon.code, discountCents: 0 } : {}),
        ...(affiliate ? { affiliateCode: affiliate.code } : {}),
      },
    }));
    if (coupon?.ok) {
      await prisma.coupon.update({ where: { code: coupon.code }, data: { uses: { increment: 1 } } });
    }
    await completePurchase(purchase.id);
    redirect("/dashboard/purchases?acquired=1");
  }

  const purchase =
    existing ??
    (await prisma.purchase.create({
      data: {
        amountCents,
        commissionCents,
        status: "PENDING",
        buyerId: user.sub,
        agentId: agent.id,
        ...(coupon?.ok ? { couponCode: coupon.code, discountCents } : {}),
        ...(affiliate ? { affiliateCode: affiliate.code } : {}),
      },
    }));
  if (coupon?.ok && !existing) {
    await prisma.coupon.update({ where: { code: coupon.code }, data: { uses: { increment: 1 } } });
  }

  const stripe = getStripe();

  if (stripe) {
    const session = await stripe.checkout.sessions.create({
      mode: "payment",
      line_items: [
        {
          price_data: {
            currency: agent.currency,
            product_data: {
              name: `${agent.name} license`,
              description: agent.tagline,
              metadata: { agentId: agent.id },
            },
            unit_amount: amountCents,
          },
          quantity: 1,
        },
      ],
      metadata: { purchaseId: purchase.id, agentId: agent.id },
      expires_at: Math.floor(Date.now() / 1000) + 30 * 60,
      success_url: `${appUrl()}/checkout/success?session_id={CHECKOUT_SESSION_ID}`,
      cancel_url: `${appUrl()}/checkout/${agent.slug}?canceled=1`,
    });

    await prisma.purchase.update({
      where: { id: purchase.id },
      data: { stripeSessionId: session.id },
    });

    if (!session.url) redirect(`/checkout/${agent.slug}?error=session`);
    redirect(session.url);
  }

  redirect(`/checkout/mock/${purchase.id}`);
}

export async function completeMockPaymentAction(formData: FormData): Promise<void> {
  const user = await requireUser();
  const purchaseId = String(formData.get("purchaseId") ?? "");

  const purchase = await prisma.purchase.findUnique({ where: { id: purchaseId } });
  if (!purchase || purchase.buyerId !== user.sub) redirect("/dashboard/purchases");

  await prisma.purchase.update({
    where: { id: purchaseId },
    data: { stripePaymentIntent: `mock_pi_${purchaseId.slice(-10)}` },
  });
  await completePurchase(purchaseId);
  redirect("/dashboard/purchases?paid=1");
}
