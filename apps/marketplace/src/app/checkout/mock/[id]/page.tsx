import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { CreditCard, TestTube } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { completeMockPaymentAction } from "../../actions";

export const metadata: Metadata = { title: "Test checkout" };

export default async function MockCheckoutPage(props: PageProps<"/checkout/mock/[id]">) {
  const params = await props.params;
  const user = await requireUser();

  const purchase = await prisma.purchase.findUnique({
    where: { id: params.id },
    include: { agent: { select: { name: true, tagline: true, slug: true } } },
  });
  if (!purchase || purchase.buyerId !== user.sub) notFound();
  if (purchase.status === "COMPLETED") redirect("/dashboard/purchases");
  if (purchase.amountCents === 0) redirect(`/checkout/${purchase.agent.slug}`);

  const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

  return (
    <div className="mx-auto max-w-md px-4 py-14 sm:px-6">
      <div className="rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-7 shadow-sm">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-2.5 py-1 text-xs font-medium text-ink-600 dark:text-ink-300">
          <TestTube className="h-3.5 w-3.5" /> Test-mode checkout
        </span>

        <h1 className="mt-4 text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Complete your purchase
        </h1>
        <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
          Stripe test keys are not configured, so this checkout is simulated. No card is charged.
        </p>

        <dl className="mt-6 space-y-3 rounded-xl bg-ink-50 dark:bg-ink-800 p-4 text-sm">
          <div className="flex justify-between gap-3">
            <dt className="text-ink-500 dark:text-ink-400">Agent</dt>
            <dd className="font-medium text-ink-900 dark:text-ink-100">{purchase.agent.name}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt className="text-ink-500 dark:text-ink-400">Order total</dt>
            <dd className="font-semibold text-ink-950 dark:text-white">{money(purchase.amountCents)}</dd>
          </div>
        </dl>

        <form action={completeMockPaymentAction} className="mt-6">
          <input type="hidden" name="purchaseId" value={purchase.id} />
          <button
            type="submit"
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-brand-600 px-5 py-3 text-sm font-semibold text-white transition hover:bg-brand-700"
          >
            <CreditCard className="h-4 w-4" />
            Simulate successful payment
          </button>
        </form>

        <p className="mt-4 text-center text-xs text-ink-400">
          <Link href={`/checkout/${purchase.agent.slug}`} className="underline hover:text-ink-600">
            Cancel and go back
          </Link>
        </p>
      </div>
    </div>
  );
}
