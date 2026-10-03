import type { Metadata } from "next";
import { CheckCircle2, EyeOff, MessageSquare } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatDate } from "@/lib/utils";
import { publishReviewAction, hideReviewAction } from "../actions";

export const metadata: Metadata = { title: "Reviews moderation" };

export default async function AdminReviewsPage(props: PageProps<"/admin/reviews">) {
  const searchParams = await props.searchParams;

  const reviews = await prisma.review.findMany({
    where: { status: "PENDING" },
    orderBy: { createdAt: "asc" },
    include: {
      buyer: { select: { name: true, email: true } },
      agent: { select: { name: true, slug: true } },
    },
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">Reviews awaiting moderation</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Published reviews update the agent&apos;s average rating immediately.
      </p>

      {searchParams.published === "1" && (
        <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          Review published — the agent&apos;s rating has been recalculated.
        </div>
      )}
      {searchParams.hidden === "1" && (
        <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Review hidden from the marketplace and the agent&apos;s rating recalculated.
        </div>
      )}

      {reviews.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <MessageSquare className="mx-auto h-8 w-8 text-ink-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">Queue is clear</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            No reviews are waiting for moderation.
          </p>
        </div>
      ) : (
        <ul className="mt-6 space-y-4">
          {reviews.map((review) => (
            <li key={review.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                    {review.buyer.name.charAt(0)}
                  </span>
                  <span className="text-sm font-medium text-ink-900 dark:text-ink-100">{review.buyer.name}</span>
                  <span className="text-xs text-ink-400">on {review.agent.name}</span>
                </div>
                <span className="text-sm font-semibold text-ink-900 dark:text-ink-100">{review.rating}/5</span>
              </div>

              <h3 className="mt-3 text-sm font-semibold text-ink-900 dark:text-ink-100">{review.title}</h3>
              <p className="mt-1 text-sm leading-6 text-ink-600 dark:text-ink-300">{review.body}</p>
              <p className="mt-2 text-xs text-ink-400">
                {review.buyer.email} · submitted {formatDate(review.createdAt)}
              </p>

              <div className="mt-4 flex gap-3 border-t border-ink-100 dark:border-ink-800 pt-4">
                <form action={publishReviewAction} className="flex-1">
                  <input type="hidden" name="reviewId" value={review.id} />
                  <button
                    type="submit"
                    className="flex w-full items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700"
                  >
                    <CheckCircle2 className="h-4 w-4" />
                    Publish
                  </button>
                </form>
                <form action={hideReviewAction} className="flex-1">
                  <input type="hidden" name="reviewId" value={review.id} />
                  <button
                    type="submit"
                    className="flex w-full items-center justify-center gap-2 rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-4 py-2.5 text-sm font-semibold text-ink-600 dark:text-ink-300 transition hover:bg-ink-50 dark:hover:bg-ink-800"
                  >
                    <EyeOff className="h-4 w-4" />
                    Hide
                  </button>
                </form>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
