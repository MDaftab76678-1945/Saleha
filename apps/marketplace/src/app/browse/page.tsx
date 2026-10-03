import type { Metadata } from "next";
import Link from "next/link";
import { AgentCard } from "@/components/AgentCard";
import { BrowseFilters } from "@/components/BrowseFilters";
import { MiniBot } from "@/components/MiniBot";
import { SearchBar } from "@/components/SearchBar";
import { searchFederated } from "@/lib/federated";
import { browseAgents, listCategories, type SortOption } from "@/lib/queries";
import { prisma } from "@/lib/db";
import { cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Browse agents",
  description: "Search and filter autonomous AI agents by category, pricing and trust signals.",
};

const pricingValues = new Set(["FREE", "FIXED", "SUBSCRIPTION"]);
const sortValues = new Set<SortOption>(["trending", "newest", "rating", "price-asc", "price-desc"]);
const riskValues = new Set(["LOW", "MEDIUM", "HIGH"]);
const modeValues = new Set(["hybrid", "semantic", "keyword"]);

export default async function BrowsePage(props: PageProps<"/browse">) {
  const params = await props.searchParams;

  const filters = {
    q: typeof params.q === "string" ? params.q : undefined,
    category: typeof params.category === "string" ? params.category : undefined,
    pricing:
      typeof params.pricing === "string" && pricingValues.has(params.pricing)
        ? (params.pricing as "FREE" | "FIXED" | "SUBSCRIPTION")
        : undefined,
    sort:
      typeof params.sort === "string" && sortValues.has(params.sort as SortOption)
        ? (params.sort as SortOption)
        : "trending",
    verified: params.verified === "true",
    skill: typeof params.skill === "string" && params.skill ? params.skill : undefined,
    risk:
      typeof params.risk === "string" && riskValues.has(params.risk)
        ? (params.risk as "LOW" | "MEDIUM" | "HIGH")
        : undefined,
    page: typeof params.page === "string" ? Number(params.page) || 1 : 1,
    mode:
      typeof params.mode === "string" && modeValues.has(params.mode)
        ? (params.mode as "hybrid" | "semantic" | "keyword")
        : undefined,
    scope: params.scope === "all" ? ("all" as const) : ("marketplace" as const),
  };

  const [market, categories, skills, registryItems] = await Promise.all([
    browseAgents(filters),
    listCategories(),
    prisma.skill.findMany({ orderBy: { installs: "desc" }, select: { slug: true, name: true } }),
    filters.scope === "all" && filters.q ? searchFederated(filters.q, 12) : Promise.resolve([]),
  ]);
  const { agents, total, page, pages } = market;

  function baseQuery(): URLSearchParams {
    const query = new URLSearchParams();
    if (filters.q) query.set("q", filters.q);
    if (filters.category) query.set("category", filters.category);
    if (filters.pricing) query.set("pricing", filters.pricing);
    if (filters.sort && filters.sort !== "trending") query.set("sort", filters.sort);
    if (filters.verified) query.set("verified", "true");
    if (filters.skill) query.set("skill", filters.skill);
    if (filters.risk) query.set("risk", filters.risk);
    if (filters.mode && filters.mode !== "hybrid") query.set("mode", filters.mode);
    if (filters.scope === "all") query.set("scope", "all");
    return query;
  }

  function pageHref(target: number): string {
    const query = baseQuery();
    if (target > 1) query.set("page", String(target));
    return `/browse${query.toString() ? `?${query}` : ""}`;
  }

  function modeHref(mode: "hybrid" | "semantic" | "keyword"): string {
    const query = baseQuery();
    if (mode === "hybrid") query.delete("mode");
    else query.set("mode", mode);
    return `/browse${query.toString() ? `?${query}` : ""}`;
  }

  function scopeHref(scope: "marketplace" | "all"): string {
    const query = baseQuery();
    if (scope === "all") query.set("scope", "all");
    else query.delete("scope");
    query.delete("page");
    return `/browse${query.toString() ? `?${query}` : ""}`;
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-4">
        <div>
          <p className="eyebrow mb-2 text-brand-700 dark:text-brand-300">No. 02 — The catalogue</p>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">Browse agents</h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            {total} published agent{total === 1 ? "" : "s"}
            {filters.q ? ` matching “${filters.q}”` : ""}.
          </p>
        </div>
        <SearchBar />
        {filters.q && (
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-ink-400">Search mode:</span>
            {(["hybrid", "semantic", "keyword"] as const).map((mode) => {
              const active = (filters.mode ?? "hybrid") === mode;
              return (
                <Link
                  key={mode}
                  href={modeHref(mode)}
                  className={
                    active
                      ? "rounded-full border border-brand-300 bg-brand-50 px-3 py-1 font-medium text-brand-700 dark:bg-brand-500/15 dark:text-brand-300"
                      : "rounded-full border border-ink-300 px-3 py-1 font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                  }
                >
                  {mode === "hybrid" ? "Hybrid" : mode === "semantic" ? "Semantic" : "Keyword"}
                </Link>
              );
            })}
            <span className="mx-1 text-ink-300 dark:text-ink-600">·</span>
            <span className="text-ink-400">Scope:</span>
            {(["marketplace", "all"] as const).map((scope) => {
              const active = filters.scope === scope;
              return (
                <Link
                  key={scope}
                  href={scopeHref(scope)}
                  className={
                    active
                      ? "rounded-full border border-brand-300 bg-brand-50 px-3 py-1 font-medium text-brand-700 dark:bg-brand-500/15 dark:text-brand-300"
                      : "rounded-full border border-ink-300 px-3 py-1 font-medium text-ink-600 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-300 dark:hover:bg-ink-800"
                  }
                >
                  {scope === "marketplace" ? "Marketplace" : "All registries"}
                </Link>
              );
            })}
          </div>
        )}
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[220px_1fr]">
        <aside className="lg:sticky lg:top-24 lg:self-start">
          <BrowseFilters categories={categories} skills={skills} />
        </aside>

        <section>
          {agents.length === 0 ? (
            <div className="rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-16 text-center">
              <MiniBot pose="wave" size={88} className="mx-auto" />
              <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">No agents found</h2>
              <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
                Try a broader search term, or clear your filters to see everything in the
                marketplace.
              </p>
              <Link
                href="/browse"
                className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
              >
                Clear filters
              </Link>
            </div>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {agents.map((agent) => (
                  <AgentCard key={agent.id} agent={agent} />
                ))}
              </div>

              {pages > 1 && (
                <nav className="mt-8 flex items-center justify-center gap-2" aria-label="Pagination">
                  {page > 1 && (
                    <Link
                      href={pageHref(page - 1)}
                      className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                    >
                      Previous
                    </Link>
                  )}
                  <span className="px-3 text-sm text-ink-500 dark:text-ink-400">
                    Page {page} of {pages}
                  </span>
              {page < pages && (
                <Link
                  href={pageHref(page + 1)}
                  className="rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
                >
                  Next
                </Link>
              )}
            </nav>
              )}
            </>
          )}

        {filters.scope === "all" && filters.q && (
          <div className="mt-10">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink-950 dark:text-white">
                Registry results
              </h2>
              <span className="text-xs text-ink-400">
                {registryItems.length} federated entr{registryItems.length === 1 ? "y" : "ies"} ·
                PulseMCP &amp; x402
              </span>
            </div>
            {registryItems.length === 0 ? (
              <div className="mt-4 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-8 text-center">
                <p className="text-sm text-ink-500 dark:text-ink-400">
                  No federated registry entries matched “{filters.q}”.
                </p>
              </div>
            ) : (
              <ul className="mt-4 space-y-3">
                {registryItems.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-xl border border-ink-200 bg-white p-4 dark:border-ink-700 dark:bg-ink-900"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        {item.url ? (
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-semibold text-ink-950 hover:text-brand-700 dark:text-white dark:hover:text-brand-300"
                          >
                            {item.name}
                          </a>
                        ) : (
                          <span className="font-semibold text-ink-950 dark:text-white">
                            {item.name}
                          </span>
                        )}
                        {item.description && (
                          <p className="mt-1 text-sm leading-6 text-ink-500 dark:text-ink-400">
                            {item.description}
                          </p>
                        )}
                        {item.tags.length > 0 && (
                          <p className="mt-1 text-xs text-ink-400">{item.tags.join(" · ")}</p>
                        )}
                      </div>
                      <div className="flex shrink-0 flex-wrap items-center gap-2 text-xs">
                        <span className="rounded-full border border-ink-200 bg-ink-50 px-2.5 py-0.5 font-medium text-ink-600 dark:border-ink-600 dark:bg-ink-800 dark:text-ink-300">
                          {item.source}
                        </span>
                        <span
                          className={cn(
                            "rounded-full border px-2.5 py-0.5 font-semibold",
                            item.trust.classes
                          )}
                        >
                          {item.trust.label} {item.trustScore}
                        </span>
                        <span className="text-ink-400">{Math.round(item.score * 100)}% match</span>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>
      </div>
    </div>
  );
}
