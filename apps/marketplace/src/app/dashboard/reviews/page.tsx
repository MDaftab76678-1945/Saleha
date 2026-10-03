import type { Metadata } from "next";
import Link from "next/link";
import { MessageSquare } from "lucide-react";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { formatDate } from "@/lib/utils";
import { RatingStars } from "@/components/AgentCard";

export const metadata: Metadata = { title: "My reviews" };

export default async function MyReviewsPage() {
  const user = await requireUser("/dashboard/reviews");

  const reviews = await prisma.review.findMany({
    where: { buyerId: user.sub },
    orderBy: { createdAt: "desc" },
    include: { agent: { select: { slug: true, name: true } } },
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">My reviews</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Only verified purchases can review — your reviews help other buyers.
      </p>

      {reviews.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <MessageSquare className="mx-auto h-8 w-8 text-ink-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">No reviews yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            Buy an agent and your review form will unlock on its listing page.
          </p>
          <Link
            href="/browse"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Find an agent to review
          </Link>
        </div>
      ) : (
        <ul className="mt-6 space-y-3">
          {reviews.map((review) => (
            <li key={review.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <div className="flex items-center justify-between gap-3">
                <Link
                  href={`/agents/${review.agent.slug}`}
                  className="text-sm font-semibold text-ink-950 dark:text-white hover:text-brand-700"
                >
                  {review.agent.name}
                </Link>
                <RatingStars average={review.rating} count={1} />
              </div>
              <p className="mt-2 text-sm font-medium text-ink-800 dark:text-ink-200">{review.title}</p>
              <p className="mt-1 text-sm leading-6 text-ink-600 dark:text-ink-300">{review.body}</p>
              <p className="mt-2 text-xs text-ink-400">{formatDate(review.createdAt)}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
