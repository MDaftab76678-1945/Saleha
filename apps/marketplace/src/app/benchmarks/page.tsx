import type { Metadata } from "next";
import Link from "next/link";
import { Award, BookOpen, FlaskConical } from "lucide-react";
import { listBenchmarks } from "@/lib/benchmarks";

export const metadata: Metadata = {
  title: "Benchmarks",
  description:
    "Public benchmark suites per category with Verified pass-rates — how Saleha certifies agent outcomes.",
};

export const dynamic = "force-dynamic";

export default async function BenchmarksPage() {
  const suites = await listBenchmarks();

  const groups: { categorySlug: string; suites: typeof suites }[] = [];
  for (const suite of suites) {
    const existing = groups.find((group) => group.categorySlug === suite.categorySlug);
    if (existing) existing.suites.push(suite);
    else groups.push({ categorySlug: suite.categorySlug, suites: [suite] });
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Award className="h-3.5 w-3.5" /> Outcome certification
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Benchmarks
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Every category ships with a public baseline suite. Sellers run it from the eval
          harness; a passing run mints the <strong>Verified pass-rate</strong> badge that shows
          on the listing and every card. The nightly canary re-runs stale certifications, and
          the whole catalogue is readable at{" "}
          <code className="font-mono text-xs">GET /api/benchmarks</code>.
        </p>
        <Link
          href="/docs#benchmarks"
          className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
        >
          <BookOpen className="h-4 w-4" /> How certification works
        </Link>
      </div>

      <div className="mt-10 space-y-10">
        {groups.length === 0 ? (
          <p className="rounded-xl border border-dashed border-ink-300 px-4 py-10 text-center text-sm text-ink-500">
            No benchmark suites published yet.
          </p>
        ) : (
          groups.map((group) => (
            <section key={group.categorySlug}>
              <p className="eyebrow text-brand-700 dark:text-brand-300">
                {group.categorySlug}
              </p>
              <div className="mt-3 grid gap-4 sm:grid-cols-2">
                {group.suites.map((suite) => (
                  <article
                    key={suite.slug}
                    id={suite.slug}
                    className="glass-card rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <h2 className="text-base font-semibold text-ink-950 dark:text-white">
                        {suite.name}
                      </h2>
                      <span
                        title={`Average pass rate across ${suite.certified} certified agent${suite.certified === 1 ? "" : "s"}`}
                        className="inline-flex shrink-0 items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
                      >
                        <FlaskConical className="h-3 w-3" />
                        {suite.certified > 0
                          ? `${Math.round(suite.averagePassRate * 100)}% avg`
                          : "uncertified"}
                      </span>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-ink-600 dark:text-ink-300">
                      {suite.description}
                    </p>
                    <p className="mt-3 text-xs text-ink-400">
                      {suite.caseCount} cases · {suite.certified} certified
                    </p>
                    {suite.top.length > 0 && (
                      <ul className="mt-3 space-y-1.5 border-t border-ink-100 pt-3 dark:border-ink-800">
                        {suite.top.map((row) => (
                          <li
                            key={row.slug}
                            className="flex items-center justify-between gap-3 text-sm"
                          >
                            <Link
                              href={`/agents/${row.slug}`}
                              className="truncate text-ink-700 hover:text-brand-700 dark:text-ink-300 dark:hover:text-brand-300"
                            >
                              {row.name}
                            </Link>
                            <span className="shrink-0 font-semibold text-emerald-700 dark:text-emerald-300">
                              {Math.round(row.passRate * 100)}%
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </article>
                ))}
              </div>
            </section>
          ))
        )}
      </div>
    </div>
  );
}
