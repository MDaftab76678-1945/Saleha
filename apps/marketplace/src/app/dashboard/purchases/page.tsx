import type { Metadata } from "next";
import Link from "next/link";
import { CreditCard, LifeBuoy, ShieldCheck, AlertTriangle } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate, formatPrice, cn } from "@/lib/utils";
import { openDisputeAction } from "./actions";

export const metadata: Metadata = { title: "Purchases" };

export default async function PurchasesPage(props: PageProps<"/dashboard/purchases">) {
  const user = await requireUser("/dashboard/purchases");
  const searchParams = await props.searchParams;

  const purchases = await prisma.purchase.findMany({
    where: { buyerId: user.sub, status: "COMPLETED" },
    orderBy: { createdAt: "desc" },
    include: {
      agent: { select: { slug: true, name: true, installCommand: true, pricing: true, priceCents: true, currency: true } },
      dispute: true,
    },
  });

  const justPaid = searchParams.paid === "1" || searchParams.acquired === "1";
  const disputeOpened = searchParams.dispute === "opened";

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Purchases</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Licenses you own and their install commands.</p>

      {justPaid && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Payment complete — your license is active and the install command is below.
        </div>
      )}

      {disputeOpened && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
          Your issue has been reported — support will review it from the admin console.
        </div>
      )}

      {purchases.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <CreditCard className="mx-auto h-8 w-8 text-ink-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">No purchases yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            Paid agents you buy will show up here with their install commands and receipts.
          </p>
          <Link
            href="/browse"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Browse agents
          </Link>
        </div>
      ) : (
        <ul className="mt-6 space-y-3">
          {purchases.map((purchase) => (
            <li key={purchase.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <Link
                    href={`/agents/${purchase.agent.slug}`}
                    className="text-sm font-semibold text-ink-950 dark:text-white hover:text-brand-700"
                  >
                    {purchase.agent.name}
                  </Link>
                  <p className="text-xs text-ink-500 dark:text-ink-400">
                    {formatDate(purchase.createdAt)} ·{" "}
                    {formatPrice(purchase.agent.pricing, purchase.agent.priceCents, purchase.agent.currency)}{" "}
                    · receipt #{purchase.id.slice(-8)}
                  </p>
                </div>
                <code className="rounded-lg bg-ink-950 px-3 py-1.5 font-mono text-xs text-emerald-300">
                  {purchase.agent.installCommand}
                </code>
              </div>

              <div className="mt-2 flex items-center justify-between text-xs text-ink-500 dark:text-ink-400">
                <span>Saleha Cloud subscription key issued</span>
                <Link href="/dashboard/api-keys" className="font-medium text-brand-600 hover:underline dark:text-brand-400">
                  View in API Keys →
                </Link>
              </div>

              <div className="mt-4 border-t border-ink-100 pt-3 dark:border-ink-800">
                {purchase.dispute ? (
                  <p
                    className={cn(
                      "flex items-center gap-1.5 text-xs font-medium",
                      purchase.dispute.status === "OPEN"
                        ? "text-amber-600 dark:text-amber-400"
                        : "text-emerald-600 dark:text-emerald-400"
                    )}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Issue reported ({purchase.dispute.reason}) ·{" "}
                    {purchase.dispute.status === "OPEN"
                      ? "awaiting review"
                      : purchase.dispute.resolution ?? "resolved"}{" "}
                    · opened {formatDate(purchase.dispute.createdAt)}
                  </p>
                ) : (
                  <details className="group">
                    <summary className="flex cursor-pointer list-none items-center gap-1.5 text-xs font-medium text-ink-500 transition hover:text-brand-700 dark:text-ink-400 dark:hover:text-brand-300">
                      <LifeBuoy className="h-3.5 w-3.5" />
                      Report an issue with this purchase
                    </summary>
                    <form action={openDisputeAction} className="mt-3 max-w-xl space-y-2.5">
                      <input type="hidden" name="purchaseId" value={purchase.id} />
                      <select
                        name="reason"
                        defaultValue="Not working as described"
                        className="w-full rounded-lg border border-ink-300 px-3 py-2 text-sm text-ink-800 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                      >
                        <option>Not working as described</option>
                        <option>Requesting a refund</option>
                        <option>Install or licensing issue</option>
                        <option>Other</option>
                      </select>
                      <textarea
                        name="details"
                        required
                        minLength={10}
                        maxLength={2000}
                        rows={3}
                        placeholder="What went wrong? Include error messages or steps to reproduce."
                        className="w-full rounded-lg border border-ink-300 px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                      />
                      <div className="flex items-center gap-3">
                        <button
                          type="submit"
                          className="inline-flex items-center gap-1.5 rounded-lg bg-ink-950 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-ink-800 dark:bg-ink-800 dark:hover:bg-ink-700"
                        >
                          <AlertTriangle className="h-3.5 w-3.5" /> Submit issue
                        </button>
                        <span className="text-xs text-ink-400">7-day refund window applies.</span>
                      </div>
                    </form>
                  </details>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
