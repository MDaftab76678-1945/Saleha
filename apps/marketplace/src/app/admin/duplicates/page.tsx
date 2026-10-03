import type { Metadata } from "next";
import Link from "next/link";
import { CheckCircle2, Copy, Info } from "lucide-react";
import { DUPLICATE_THRESHOLD, findDuplicateAgents } from "@/lib/dedup";

export const metadata: Metadata = { title: "Duplicate detection" };

export default async function AdminDuplicatesPage() {
  const pairs = await findDuplicateAgents();

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Duplicate detection
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Near-duplicate published agents by embedding similarity (cosine ≥{" "}
        {DUPLICATE_THRESHOLD}). Listings without embeddings are skipped.
      </p>

      {pairs.length === 0 ? (
        <div className="mt-8 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-14 text-center">
          <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">
            No near-duplicates found
          </h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
            The catalog has no published agent pairs above the similarity threshold.
          </p>
        </div>
      ) : (
        <ul className="mt-6 space-y-4">
          {pairs.map((pair) => (
            <li
              key={`${pair.aId}-${pair.bId}`}
              className="rounded-xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 flex-wrap items-center gap-3 text-sm">
                  <Link
                    href={`/agents/${pair.aSlug}`}
                    className="font-semibold text-ink-950 hover:text-brand-700 dark:text-white dark:hover:text-brand-300"
                  >
                    {pair.aName}
                  </Link>
                  <span className="text-ink-400">vs</span>
                  <Link
                    href={`/agents/${pair.bSlug}`}
                    className="font-semibold text-ink-950 hover:text-brand-700 dark:text-white dark:hover:text-brand-300"
                  >
                    {pair.bName}
                  </Link>
                </div>
                <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700">
                  {(pair.similarity * 100).toFixed(1)}% similar
                </span>
              </div>
              <p className="mt-2 font-mono text-xs text-ink-400">
                {pair.aSlug} · {pair.bSlug}
              </p>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-6 flex items-start gap-2 text-xs leading-5 text-ink-400">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        Similarity comes from the pgvector search embeddings of both listings — an exact match
        means duplicated copy. Re-run after listings change; embeddings refresh on every
        publish and update.
      </p>
      <p className="mt-2 flex items-center gap-2 text-xs text-ink-400">
        <Copy className="h-3.5 w-3.5" /> Compare side by side, then ask the seller to merge or
        differentiate the listings.
      </p>
    </div>
  );
}
