import type { Metadata } from "next";
import Link from "next/link";
import { AlertTriangle, Clock, LifeBuoy, ScrollText, ShieldCheck, Star } from "lucide-react";
import { prisma } from "@/lib/db";
import { sandboxHealth } from "@/lib/sandbox";
import { runnerCount, sandboxConcurrency } from "@/lib/sandbox-exec";
import { formatDate } from "@/lib/utils";
import { resolveDisputeAction } from "./actions";

export const metadata: Metadata = { title: "Admin overview" };

export default async function AdminOverviewPage(props: PageProps<"/admin">) {
  const searchParams = await props.searchParams;
  const dayAgo = new Date(new Date().getTime() - 24 * 60 * 60 * 1000);
  const health = await sandboxHealth();
  const concurrency = await sandboxConcurrency();
  const [userCount, agentCount, pendingListings, pendingReviews, sales, sellerCount, disputes, runModes, auditEntries] =
    await Promise.all([
      prisma.user.count(),
      prisma.agent.count(),
      prisma.agent.count({ where: { status: "PENDING" } }),
      prisma.review.count({ where: { status: "PENDING" } }),
      prisma.purchase.aggregate({
        where: { status: "COMPLETED" },
        _sum: { amountCents: true, commissionCents: true },
      }),
      prisma.user.count({ where: { role: "SELLER" } }),
      prisma.dispute.findMany({
        orderBy: { createdAt: "desc" },
        include: {
          purchase: {
            include: {
              buyer: { select: { name: true, email: true } },
              agent: { select: { name: true, slug: true } },
            },
          },
        },
      }),
      prisma.playgroundRun.groupBy({
        by: ["sandboxMode"],
        where: { createdAt: { gte: dayAgo } },
        _count: { _all: true },
      }),
      prisma.auditLog.findMany({
        orderBy: { createdAt: "desc" },
        take: 8,
      }),
    ]);

  const gmv = Math.round((sales._sum.amountCents ?? 0) / 100);
  const revenue = Math.round((sales._sum.commissionCents ?? 0) / 100);

  const stats = [
    { label: "Registered users", value: userCount.toLocaleString(), hint: `${sellerCount} sellers` },
    { label: "Listed agents", value: agentCount.toLocaleString(), hint: "all statuses" },
    { label: "Gross volume", value: `$${gmv.toLocaleString()}`, hint: "completed purchases" },
    { label: "Platform revenue", value: `$${revenue.toLocaleString()}`, hint: "15% commission" },
  ];

  const queues = [
    {
      href: "/admin/listings",
      label: "Listings awaiting approval",
      value: pendingListings,
      icon: Clock,
      empty: "All caught up — no listings in review.",
    },
    {
      href: "/admin/reviews",
      label: "Reviews awaiting moderation",
      value: pendingReviews,
      icon: Star,
      empty: "All caught up — no reviews in the queue.",
    },
  ];

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Admin overview</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Platform health and moderation queues.</p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {stats.map((stat) => (
          <div key={stat.label} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <p className="text-xs font-medium uppercase tracking-wider text-ink-400">
              {stat.label}
            </p>
            <p className="mt-2 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
              {stat.value}
            </p>
            <p className="mt-1 text-xs text-ink-400">{stat.hint}</p>
          </div>
        ))}
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        {queues.map((queue) => (
          <Link
            key={queue.href}
            href={queue.href}
            className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5 transition hover:border-brand-300"
          >
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-sm font-medium text-ink-700 dark:text-ink-300">
                <queue.icon className="h-4 w-4 text-ink-400" />
                {queue.label}
              </span>
              {queue.value > 0 ? (
                <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700">
                  {queue.value}
                </span>
              ) : (
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                  0
                </span>
              )}
            </div>
            <p className="mt-3 text-xs text-ink-400">
              {queue.value > 0 ? `${queue.value} item${queue.value > 1 ? "s" : ""} in queue` : queue.empty}
            </p>
          </Link>
        ))}
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
            <ShieldCheck className="h-4 w-4 text-emerald-600" /> Sandbox execution (24h)
          </h2>
          <div className="mt-3 flex flex-wrap gap-4 text-sm">
            <span className="text-emerald-700 dark:text-emerald-400">
              {runModes.find((m) => m.sandboxMode === "REAL")?._count._all ?? 0} real · docker
            </span>
            <span className="text-amber-700 dark:text-amber-400">
              {runModes.find((m) => m.sandboxMode === "SIMULATED")?._count._all ?? 0} simulated
            </span>
          </div>
          <p className="mt-2 text-xs text-ink-400">
            image {health.probe.includes("unavailable") ? "probe failed" : "digest-pinned"} ·{" "}
            {runnerCount()} runners · isolation: {health.probe} · slots{" "}
            {concurrency.active}/{concurrency.max} busy
          </p>
        </div>
        <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
            <ScrollText className="h-4 w-4 text-brand-600" /> Admin audit log
          </h2>
          {auditEntries.length === 0 ? (
            <p className="mt-3 text-xs text-ink-400">No admin actions recorded yet.</p>
          ) : (
            <ul className="mt-2 space-y-1.5 text-xs text-ink-500 dark:text-ink-400">
              {auditEntries.map((entry) => (
                <li key={entry.id} className="flex items-center justify-between gap-3">
                  <span className="truncate font-mono text-ink-700 dark:text-ink-300">
                    {entry.action}
                  </span>
                  <span className="shrink-0">{formatDate(entry.createdAt)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="mt-6">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
          <LifeBuoy className="h-4 w-4 text-brand-600" /> Buyer disputes & refunds
          {disputes.filter((d) => d.status === "OPEN").length > 0 && (
            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-700">
              {disputes.filter((d) => d.status === "OPEN").length} open
            </span>
          )}
        </h2>

        {typeof searchParams.dispute === "string" && searchParams.dispute === "resolved" && (
          <p className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
            Dispute resolved. Any refund is marked on the purchase.
          </p>
        )}

        {disputes.length === 0 ? (
          <p className="mt-3 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-6 text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
            No disputes reported. Buyer issues from the purchases page land here.
          </p>
        ) : (
          <ul className="mt-3 space-y-3">
            {disputes.map((dispute) => (
              <li
                key={dispute.id}
                className="rounded-xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm">
                    <span className="font-semibold text-ink-950 dark:text-white">
                      {dispute.reason}
                    </span>{" "}
                    <span className="text-ink-500 dark:text-ink-400">
                      · {dispute.purchase.buyer.name} on{" "}
                      <Link
                        href={`/agents/${dispute.purchase.agent.slug}`}
                        className="font-medium text-brand-700 hover:underline dark:text-brand-300"
                      >
                        {dispute.purchase.agent.name}
                      </Link>{" "}
                      · ${((dispute.purchase.amountCents ?? 0) / 100).toFixed(2)} ·{" "}
                      {formatDate(dispute.createdAt)}
                    </span>
                  </div>
                  <span
                    className={
                      dispute.status === "OPEN"
                        ? "rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700 dark:bg-amber-500/15 dark:text-amber-300"
                        : "rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                    }
                  >
                    {dispute.status}
                  </span>
                </div>
                <p className="mt-2 text-sm text-ink-600 dark:text-ink-300">{dispute.details}</p>
                {dispute.resolution && (
                  <p className="mt-1 text-xs text-ink-400">Resolution: {dispute.resolution}</p>
                )}

                {dispute.status === "OPEN" && (
                  <form action={resolveDisputeAction} className="mt-3 flex flex-wrap items-end gap-2">
                    <input type="hidden" name="disputeId" value={dispute.id} />
                    <label className="min-w-0 flex-1 text-xs font-medium text-ink-500 dark:text-ink-400">
                      Resolution note
                      <input
                        name="resolution"
                        placeholder="Refund issued — agent fails on ARM hosts"
                        className="mt-1 w-full rounded-lg border border-ink-300 px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                      />
                    </label>
                    <label className="flex items-center gap-1.5 py-2 text-xs font-medium text-ink-600 dark:text-ink-300">
                      <input type="checkbox" name="refund" className="h-4 w-4 rounded border-ink-300" />
                      Issue refund
                    </label>
                    <button
                      type="submit"
                      className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                    >
                      Resolve
                    </button>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-6 flex items-start gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 p-5 text-sm text-ink-600 dark:text-ink-300">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
        <p>
          Approving a listing publishes it immediately. Rejected listings return to the seller as
          drafts with your note attached to their activity log.
        </p>
      </div>
    </div>
  );
}
