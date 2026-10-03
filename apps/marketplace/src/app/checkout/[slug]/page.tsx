import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Lock, ShieldCheck, Tag, TestTube, X } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { getStripe } from "@/lib/stripe";
import { resolveCoupon } from "@/lib/commerce";
import { startCheckoutAction } from "../actions";

export const metadata: Metadata = { title: "Checkout" };

export default async function CheckoutPage(props: PageProps<"/checkout/[slug]">) {
  const params = await props.params;
  const searchParams = await props.searchParams;

  const agent = await prisma.agent.findUnique({
    where: { slug: params.slug },
    include: { seller: { select: { name: true } } },
  });
  if (!agent || agent.status !== "PUBLISHED") notFound();

  const user = await requireUser(`/checkout/${agent.slug}`);

  const existing = await prisma.purchase.findFirst({
    where: { agentId: agent.id, buyerId: user.sub, status: "COMPLETED" },
  });
  if (existing) redirect("/dashboard/purchases");

  const amount = agent.pricing === "FREE" ? 0 : agent.priceCents ?? 0;
  const couponInput = typeof searchParams.coupon === "string" ? searchParams.coupon : "";
  const coupon = await resolveCoupon(couponInput, agent.id, amount);
  const discountCents = coupon?.ok ? coupon.discountCents : 0;
  const total = Math.max(0, amount - discountCents);
  const stripeEnabled = Boolean(getStripe());
  const canceled = searchParams.canceled === "1";

  const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 lg:px-8">
      <div className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href={`/agents/${agent.slug}`} className="hover:text-ink-900 dark:hover:text-ink-50">
          {agent.name}
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">Checkout</span>
      </div>

      <h1 className="mt-4 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
        {amount === 0 ? "Add to your library" : "Order summary"}
      </h1>

      {canceled && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Checkout was canceled — you have not been charged.
        </div>
      )}
      {typeof searchParams.error === "string" && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          Something went wrong starting checkout. Please try again.
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-6">
          <div className="flex items-start gap-4">
            <span className="flex h-11 w-11 items-center justify-center rounded-lg bg-brand-600 text-base font-bold text-white">
              {agent.name.charAt(0)}
            </span>
            <div>
              <p className="text-sm font-semibold text-ink-950 dark:text-white">{agent.name}</p>
              <p className="mt-0.5 text-sm text-ink-500 dark:text-ink-400">{agent.tagline}</p>
              <p className="mt-1 text-xs text-ink-400">
                Sold by {agent.seller.name} · v{agent.version} ·{" "}
                {agent.pricing === "SUBSCRIPTION" ? "billed monthly" : "one-time license"}
              </p>
            </div>
          </div>

          <dl className="mt-6 space-y-3 border-t border-ink-100 dark:border-ink-800 pt-5 text-sm">
            <div className="flex justify-between">
              <dt className="text-ink-500 dark:text-ink-400">License</dt>
              <dd className="font-medium text-ink-900 dark:text-ink-100">
                {agent.pricing === "SUBSCRIPTION" ? "Monthly subscription" : "Perpetual"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-500 dark:text-ink-400">Updates</dt>
              <dd className="font-medium text-ink-900 dark:text-ink-100">Included</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-ink-500 dark:text-ink-400">Buyer protection</dt>
              <dd className="font-medium text-emerald-700">7-day refund window</dd>
            </div>
            {discountCents > 0 && coupon?.ok && (
              <div className="flex justify-between">
                <dt className="text-ink-500 dark:text-ink-400">
                  Coupon {coupon.code} (−{coupon.percentOff}%)
                </dt>
                <dd className="font-medium text-emerald-700 dark:text-emerald-400">
                  −{money(discountCents)}
                </dd>
              </div>
            )}
            <div className="flex justify-between border-t border-ink-100 dark:border-ink-800 pt-3 text-base">
              <dt className="font-semibold text-ink-900 dark:text-ink-100">Total</dt>
              <dd className="font-semibold text-ink-950 dark:text-white">
                {total === 0
                  ? "Free"
                  : `${money(total)}${agent.pricing === "SUBSCRIPTION" ? "/mo" : ""}`}
              </dd>
            </div>
          </dl>

          {amount > 0 && (
            <div className="mt-5 border-t border-ink-100 pt-4 dark:border-ink-800">
              {coupon?.ok ? (
                <div className="flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
                  <span className="flex items-center gap-1.5">
                    <Tag className="h-3.5 w-3.5" /> {coupon.code} applied — you save {money(discountCents)}
                  </span>
                  <Link
                    href={`/checkout/${agent.slug}`}
                    className="inline-flex items-center gap-1 font-semibold hover:underline"
                    aria-label="Remove coupon"
                  >
                    <X className="h-3.5 w-3.5" /> Remove
                  </Link>
                </div>
              ) : (
                <form method="get" className="flex items-center gap-2">
                  <input
                    type="text"
                    name="coupon"
                    defaultValue={couponInput}
                    placeholder="Coupon code"
                    aria-label="Coupon code"
                    className="min-w-0 flex-1 rounded-lg border border-ink-300 px-3 py-2 text-sm uppercase text-ink-800 placeholder:normal-case placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                  />
                  <button
                    type="submit"
                    className="rounded-lg border border-ink-300 px-3.5 py-2 text-sm font-semibold text-ink-700 transition hover:border-brand-400 hover:text-brand-700 dark:border-ink-600 dark:text-ink-200"
                  >
                    Apply
                  </button>
                </form>
              )}
              {couponInput && coupon && !coupon.ok && (
                <p className="mt-2 flex items-center gap-1.5 text-xs text-red-600 dark:text-red-400">
                  <X className="h-3.5 w-3.5" /> {coupon.error}
                </p>
              )}
            </div>
          )}
        </div>

        <aside className="space-y-4">
          <form action={startCheckoutAction.bind(null, agent.slug)}>
            {coupon?.ok && <input type="hidden" name="coupon" value={coupon.code} />}
            <button
              type="submit"
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-700"
            >
              {total === 0 ? (
                <>Add to library</>
              ) : (
                <>
                  <Lock className="h-4 w-4" />
                  {stripeEnabled ? `Pay ${money(total)}` : `Complete purchase ${money(total)}`}
                </>
              )}
            </button>
          </form>

          <p className="flex items-start gap-2 text-xs leading-5 text-ink-500 dark:text-ink-400">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
            Payment is processed securely. Your license and install command appear instantly in
            your dashboard.
          </p>

          {!stripeEnabled && amount > 0 && (
            <p className="flex items-start gap-2 rounded-lg border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-3 py-2.5 text-xs leading-5 text-ink-500 dark:text-ink-400">
              <TestTube className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              Stripe keys not configured — test-mode checkout is simulated locally. No card is
              charged.
            </p>
          )}

          <p className="text-xs text-ink-400">Signed in as {user.email}.</p>
        </aside>
      </div>
    </div>
  );
}
