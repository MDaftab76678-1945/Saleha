import type { Metadata } from "next";
import Link from "next/link";
import { Inbox } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatDate } from "@/lib/utils";
import {
  approveListingAction,
  hideReviewAction,
  publishReviewAction,
  rejectListingAction,
  resolveDisputeAction,
  updateAgentFlagsAction,
} from "../actions";

export const metadata: Metadata = { title: "Action center" };

export default async function AdminActionsPage() {
  const [pendingListings, pendingListingsCount, pendingReviews, pendingReviewsCount, openDisputes, openDisputesCount, quarantined, quarantinedCount] =
    await Promise.all([
      prisma.agent.findMany({
        where: { status: "PENDING" },
        orderBy: { createdAt: "asc" },
        take: 5,
        select: {
          id: true,
          name: true,
          slug: true,
          createdAt: true,
          seller: { select: { email: true } },
        },
      }),
      prisma.agent.count({ where: { status: "PENDING" } }),
      prisma.review.findMany({
        where: { status: "PENDING" },
        orderBy: { createdAt: "asc" },
        take: 5,
        select: {
          id: true,
          rating: true,
          title: true,
          createdAt: true,
          agent: { select: { slug: true, name: true } },
        },
      }),
      prisma.review.count({ where: { status: "PENDING" } }),
      prisma.dispute.findMany({
        where: { status: "OPEN" },
        orderBy: { createdAt: "asc" },
        take: 5,
        select: {
          id: true,
          reason: true,
          createdAt: true,
          purchase: { select: { agent: { select: { slug: true, name: true } } } },
        },
      }),
      prisma.dispute.count({ where: { status: "OPEN" } }),
      prisma.agent.findMany({
        where: { status: "QUARANTINED" },
        orderBy: { updatedAt: "desc" },
        take: 5,
        select: { id: true, name: true, slug: true },
      }),
      prisma.agent.count({ where: { status: "QUARANTINED" } }),
    ]);

  const total = pendingListingsCount + pendingReviewsCount + openDisputesCount + quarantinedCount;

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Action center
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Every pending decision in one queue — approve or dismiss each card.{" "}
        {total === 0 ? "Queue is clear." : `${total} waiting.`}
      </p>

      <section className="mt-6">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
          Listings awaiting review ({pendingListingsCount})
        </h2>
        {pendingListings.length === 0 ? (
          <p className="mt-2 text-sm text-ink-400">Nothing waiting.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {pendingListings.map((agent) => (
              <li
                key={agent.id}
                className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="text-sm font-medium text-ink-900 dark:text-ink-100 hover:underline"
                    >
                      {agent.name}
                    </Link>
                    <p className="mt-0.5 text-xs text-ink-400">
                      {agent.seller.email} · submitted {formatDate(agent.createdAt)}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <form action={approveListingAction}>
                      <input type="hidden" name="agentId" value={agent.id} />
                      <button
                        type="submit"
                        className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                      >
                        Approve & publish
                      </button>
                    </form>
                    <form action={rejectListingAction} className="flex gap-2">
                      <input type="hidden" name="agentId" value={agent.id} />
                      <input
                        name="note"
                        placeholder="Reason (optional)"
                        className="w-36 rounded-lg border border-ink-300 dark:border-ink-600 px-2 py-1.5 text-xs outline-none focus:border-brand-500"
                      />
                      <button
                        type="submit"
                        className="rounded-lg border border-ink-300 px-3 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300"
                      >
                        Dismiss
                      </button>
                    </form>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
          Reviews awaiting moderation ({pendingReviewsCount})
        </h2>
        {pendingReviews.length === 0 ? (
          <p className="mt-2 text-sm text-ink-400">Nothing waiting.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {pendingReviews.map((review) => (
              <li
                key={review.id}
                className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                      {review.title}{" "}
                      <span className="text-xs font-normal text-ink-400">
                        ★ {review.rating} · on{" "}
                        <Link
                          href={`/agents/${review.agent.slug}`}
                          className="hover:underline"
                        >
                          {review.agent.name}
                        </Link>
                      </span>
                    </p>
                    <p className="mt-0.5 text-xs text-ink-400">
                      submitted {formatDate(review.createdAt)}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <form action={publishReviewAction}>
                      <input type="hidden" name="reviewId" value={review.id} />
                      <button
                        type="submit"
                        className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                      >
                        Publish
                      </button>
                    </form>
                    <form action={hideReviewAction}>
                      <input type="hidden" name="reviewId" value={review.id} />
                      <button
                        type="submit"
                        className="rounded-lg border border-ink-300 px-3 py-1.5 text-xs font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300"
                      >
                        Dismiss
                      </button>
                    </form>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
          Open disputes ({openDisputesCount})
        </h2>
        {openDisputes.length === 0 ? (
          <p className="mt-2 text-sm text-ink-400">Nothing waiting.</p>
        ) : (
          <ul className="mt-3 space-y-3">
            {openDisputes.map((dispute) => (
              <li
                key={dispute.id}
                className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                  {dispute.reason}{" "}
                  <span className="text-xs font-normal text-ink-400">
                    ·{" "}
                    <Link
                      href={`/agents/${dispute.purchase.agent.slug}`}
                      className="hover:underline"
                    >
                      {dispute.purchase.agent.name}
                    </Link>{" "}
                    · {formatDate(dispute.createdAt)}
                  </span>
                </p>
                <form action={resolveDisputeAction} className="mt-3 flex flex-wrap gap-2">
                  <input type="hidden" name="disputeId" value={dispute.id} />
                  <input
                    name="resolution"
                    placeholder="Resolution note"
                    className="min-w-48 flex-1 rounded-lg border border-ink-300 dark:border-ink-600 px-2 py-1.5 text-xs outline-none focus:border-brand-500"
                  />
                  <label className="inline-flex items-center gap-1.5 text-xs text-ink-600 dark:text-ink-300">
                    <input type="checkbox" name="refund" className="h-3.5 w-3.5" /> Refund
                  </label>
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                  >
                    Resolve
                  </button>
                </form>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="mt-8">
        <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
          Quarantined agents ({quarantinedCount})
        </h2>
        {quarantined.length === 0 ? (
          <p className="mt-2 flex items-center gap-1.5 text-sm text-ink-400">
            <Inbox className="h-4 w-4" /> Nothing waiting.
          </p>
        ) : (
          <ul className="mt-3 space-y-3">
            {quarantined.map((agent) => (
              <li
                key={agent.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <Link
                  href={`/agents/${agent.slug}`}
                  className="text-sm font-medium text-ink-900 dark:text-ink-100 hover:underline"
                >
                  {agent.name}
                </Link>
                <form action={updateAgentFlagsAction}>
                  <input type="hidden" name="agentId" value={agent.id} />
                  <input type="hidden" name="flag" value="status" />
                  <input type="hidden" name="value" value="true" />
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                  >
                    Restore listing
                  </button>
                </form>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
