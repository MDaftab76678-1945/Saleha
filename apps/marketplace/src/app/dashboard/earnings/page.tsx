import type { Metadata } from "next";
import Link from "next/link";
import { BadgeDollarSign } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate } from "@/lib/utils";

export const metadata: Metadata = { title: "Earnings" };

import { COMMISSION_RATES } from "@/lib/stripe";

export default async function EarningsPage() {
  const user = await requireUser("/dashboard/earnings");

  const purchases = await prisma.purchase.findMany({
    where: { agent: { sellerId: user.sub }, status: "COMPLETED" },
    orderBy: { createdAt: "desc" },
    take: 50,
    include: { agent: { select: { name: true, slug: true } }, buyer: { select: { email: true } } },
  });

  const usage = await prisma.usageRecord.aggregate({
    where: { agent: { sellerId: user.sub } },
    _sum: { amountCents: true, quantity: true },
  });

  const totalGross = purchases.reduce((sum, purchase) => sum + purchase.amountCents, 0);
  const totalCommission = purchases.reduce((sum, purchase) => sum + purchase.commissionCents, 0);
  const totalNet = totalGross - totalCommission;

  const money = (cents: number) => `$${(cents / 100).toFixed(2)}`;

  const monthLabel = new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric" });
  const statementMonths = Array.from({ length: 6 }, (_, i) => {
    const d = new Date();
    d.setDate(1);
    d.setMonth(d.getMonth() - i);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    return { key, label: monthLabel.format(d) };
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Earnings</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        You keep {Math.round((1 - COMMISSION_RATES.agent) * 100)}% of agent sales and{" "}
        {Math.round((1 - COMMISSION_RATES.skill) * 100)}% of skill sales — every rupee of the
        platform fee funds hospitals and good work. Payouts land via Stripe Connect.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4">
          <p className="text-xs text-ink-500 dark:text-ink-400">Gross sales</p>
          <p className="mt-1 text-2xl font-semibold text-ink-950 dark:text-white">{money(totalGross)}</p>
        </div>
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4">
          <p className="text-xs text-ink-500 dark:text-ink-400">Platform fee (20% agents · 15% skills)</p>
          <p className="mt-1 text-2xl font-semibold text-ink-950 dark:text-white">−{money(totalCommission)}</p>
        </div>
        <div className="rounded-xl border border-brand-200 bg-brand-50 p-4 dark:border-brand-500/30 dark:bg-brand-500/10">
          <p className="text-xs text-brand-700 dark:text-brand-300">Your net earnings</p>
          <p className="mt-1 text-2xl font-semibold text-brand-900 dark:text-brand-100">{money(totalNet)}</p>
        </div>
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4">
          <p className="text-xs text-ink-500 dark:text-ink-400">API usage revenue</p>
          <p className="mt-1 text-2xl font-semibold text-ink-950 dark:text-white">
            {money(usage._sum.amountCents ?? 0)}
          </p>
          <p className="mt-0.5 text-[11px] text-ink-400">
            {(usage._sum.quantity ?? 0).toLocaleString()} paid invokes · 85% to you
          </p>
        </div>
      </div>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Payout statements</h2>
        <p className="mt-1 text-xs text-ink-500 dark:text-ink-400">
          PDF breakdown of license sales, platform fees and API usage revenue per month.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          {statementMonths.map((month) => (
            <a
              key={month.key}
              href={`/api/payouts/statement?month=${month.key}`}
              className="rounded-lg border border-ink-300 px-3 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
            >
              {month.label} · PDF
            </a>
          ))}
        </div>
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Recent sales</h2>

        {purchases.length === 0 ? (
          <div className="mt-3 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-12 text-center">
            <BadgeDollarSign className="mx-auto h-8 w-8 text-ink-400" />
            <h3 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">No sales yet</h3>
            <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
              Publish an agent, submit it for review, and sales will appear here with a full
              payout breakdown.
            </p>
            <Link
              href="/dashboard/agents/new"
              className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
            >
              Publish an agent
            </Link>
          </div>
        ) : (
          <div className="mt-3 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
            <table className="w-full text-sm">
              <thead className="border-b border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 text-left text-xs text-ink-500 dark:text-ink-400">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Agent</th>
                  <th className="px-4 py-2.5 font-medium">Buyer</th>
                  <th className="px-4 py-2.5 font-medium">Date</th>
                  <th className="px-4 py-2.5 text-right font-medium">Gross</th>
                  <th className="px-4 py-2.5 text-right font-medium">Fee</th>
                  <th className="px-4 py-2.5 text-right font-medium">Net</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100">
                {purchases.map((purchase) => (
                  <tr key={purchase.id}>
                    <td className="px-4 py-2.5">
                      <Link
                        href={`/agents/${purchase.agent.slug}`}
                        className="font-medium text-ink-900 dark:text-ink-100 hover:text-brand-700"
                      >
                        {purchase.agent.name}
                      </Link>
                    </td>
                    <td className="px-4 py-2.5 text-ink-500 dark:text-ink-400">{purchase.buyer.email}</td>
                    <td className="px-4 py-2.5 text-ink-500 dark:text-ink-400">{formatDate(purchase.createdAt)}</td>
                    <td className="px-4 py-2.5 text-right">{money(purchase.amountCents)}</td>
                    <td className="px-4 py-2.5 text-right text-red-600">
                      −{money(purchase.commissionCents)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-semibold text-ink-900 dark:text-ink-100">
                      {money(purchase.amountCents - purchase.commissionCents)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
