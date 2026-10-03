import type { Metadata } from "next";
import Link from "next/link";
import { Activity, Crown, Download, Star, TrendingUp } from "lucide-react";
import { prisma } from "@/lib/db";
import { agentCardSelect, formatCompactNumber, formatPrice, type AgentCardData } from "@/lib/utils";
import { RiskBadge } from "@/components/AgentCard";

export const metadata: Metadata = {
  title: "Leaderboard",
  description: "Top-rated and most-installed autonomous AI agents on Saleha.",
};

export default async function LeaderboardPage() {
  const now = new Date();
  const weekAgo = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000);
  const [topRated, mostInstalled, categories, moverGroups] = await Promise.all([
    prisma.agent.findMany({
      where: { status: "PUBLISHED", ratingCount: { gte: 1 } },
      select: agentCardSelect(),
      orderBy: [{ ratingAverage: "desc" }, { ratingCount: "desc" }],
      take: 10,
    }),
    prisma.agent.findMany({
      where: { status: "PUBLISHED" },
      select: agentCardSelect(),
      orderBy: [{ downloads: "desc" }],
      take: 10,
    }),
    prisma.category.findMany({
      orderBy: { name: "asc" },
      include: {
        agents: {
          where: { status: "PUBLISHED" },
          select: agentCardSelect(),
          orderBy: [{ ratingAverage: "desc" }, { downloads: "desc" }],
          take: 3,
        },
      },
    }),
    prisma.agentEvent.groupBy({
      by: ["agentId"],
      where: { createdAt: { gte: weekAgo } },
      _count: { _all: true },
      orderBy: { _count: { agentId: "desc" } },
      take: 5,
    }),
  ]);

  const evalCountGroups = await prisma.evalRun.groupBy({
    by: ["agentId"],
    where: { agentId: { in: [...topRated, ...mostInstalled].map((a) => a.id) } },
    _count: { _all: true },
  });
  const evalCountById = new Map(evalCountGroups.map((g) => [g.agentId, g._count._all]));

  const moverAgentRows = moverGroups.length
    ? await prisma.agent.findMany({
        where: { id: { in: moverGroups.map((m) => m.agentId) }, status: "PUBLISHED" },
        select: agentCardSelect(),
      })
    : [];
  const moverCountById = new Map(moverGroups.map((m) => [m.agentId, m._count._all]));
  const movers = moverAgentRows
    .map((agent) => ({ agent, events: moverCountById.get(agent.id) ?? 0 }))
    .sort((a, b) => b.events - a.events)
    .slice(0, 5);

  const podium = topRated.slice(0, 3) as AgentCardData[];

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow mb-2 text-brand-700 dark:text-brand-300">No. 04 — The standings</p>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">Leaderboard</h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Ranked by verified purchase reviews and installs across the marketplace.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-700">
          <Crown className="h-3.5 w-3.5" /> Agent of the week: {podium[0]?.name ?? "—"}
        </span>
      </div>

      {/* Podium */}
      <div className="mt-8 grid gap-4 md:grid-cols-3">
        {podium.map((agent, index) => (
          <Link
            key={agent.id}
            href={`/agents/${agent.slug}`}
            className={`relative rounded-2xl border bg-white dark:bg-ink-900 p-6 transition hover:-translate-y-0.5 hover:shadow-md ${
              index === 0 ? "border-amber-300 ring-1 ring-amber-200 md:-mt-3" : "border-ink-200 dark:border-ink-700"
            }`}
          >
            <span
              className={`absolute right-5 top-5 flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold ${
                index === 0
                  ? "bg-amber-100 text-amber-700"
                  : index === 1
                    ? "bg-ink-100 dark:bg-ink-800 text-ink-600 dark:text-ink-300"
                    : "bg-orange-50 text-orange-700"
              }`}
            >
              {index + 1}
            </span>
            <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-brand-600 text-base font-bold text-white">
              {agent.name.charAt(0)}
            </span>
            <h2 className="mt-3 text-base font-semibold text-ink-950 dark:text-white">{agent.name}</h2>
            <p className="mt-1 line-clamp-2 text-sm leading-6 text-ink-500 dark:text-ink-400">{agent.tagline}</p>
            <div className="mt-4 flex items-center gap-4 text-xs text-ink-500 dark:text-ink-400">
              <span className="flex items-center gap-1">
                <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                {agent.ratingAverage.toFixed(1)} ({agent.ratingCount})
              </span>
              <span className="flex items-center gap-1">
                <Download className="h-3.5 w-3.5" />
                {formatCompactNumber(agent.downloads)}
              </span>
              <RiskBadge level={agent.riskLevel} />
            </div>
            <p className="mt-3 text-sm font-semibold text-ink-950 dark:text-white">
              {formatPrice(agent.pricing, agent.priceCents, agent.currency)}
            </p>
          </Link>
        ))}
      </div>

      {/* Two tables */}
      <div className="mt-12 grid gap-8 lg:grid-cols-2">
        {[
          { title: "Top rated", agents: topRated, icon: Star },
          { title: "Most installed", agents: mostInstalled, icon: Download },
        ].map((table) => (
          <section key={table.title} className="overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
            <h2 className="flex items-center gap-2 border-b border-ink-200 dark:border-ink-700 px-5 py-4 text-sm font-semibold text-ink-900 dark:text-ink-100">
              <table.icon className="h-4 w-4 text-brand-600" />
              {table.title}
            </h2>
            <ol className="divide-y divide-ink-100">
              {table.agents.map((agent, index) => (
                <li key={agent.id}>
                  <Link
                    href={`/agents/${agent.slug}`}
                    className="flex items-center gap-4 px-5 py-3 transition hover:bg-ink-50 dark:hover:bg-ink-800"
                  >
                    <span className="w-5 text-center text-sm font-semibold text-ink-400">
                      {index + 1}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-ink-900 dark:text-ink-100">
                        {agent.name}
                      </span>
                      <span className="block truncate text-xs text-ink-500 dark:text-ink-400">
                        {agent.category.name} · {agent.seller.name}
                      </span>
                    </span>
                    <span className="text-right text-xs text-ink-500 dark:text-ink-400">
                      {table.title === "Top rated" ? (
                        <>
                          <span className="block font-semibold text-ink-800 dark:text-ink-200">
                            {agent.ratingAverage.toFixed(1)} ★
                          </span>
                          <span>{agent.ratingCount} reviews</span>
                        </>
                      ) : (
                        <>
                          <span className="block font-semibold text-ink-800 dark:text-ink-200">
                            {formatCompactNumber(agent.downloads)}
                          </span>
                          <span>installs</span>
                        </>
                      )}
                      <span className="mt-0.5 block text-[11px] text-brand-700 dark:text-brand-300">
                        {agent.evalPassRate != null
                          ? `Evals ${Math.round(agent.evalPassRate * 100)}%${
                              evalCountById.has(agent.id)
                                ? ` · n=${evalCountById.get(agent.id)}`
                                : ""
                            }`
                          : "Evals —"}
                      </span>
                    </span>
                  </Link>
                </li>
              ))}
            </ol>
          </section>
        ))}
      </div>

      {/* Weekly movers */}
      <section className="mt-12">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-ink-950 dark:text-white">
          <TrendingUp className="h-4 w-4 text-brand-600" /> Movers this week
          <span className="text-sm font-normal text-ink-400">· activity over the last 7 days</span>
        </h2>
        {movers.length === 0 ? (
          <p className="mt-4 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-8 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
            No marketplace activity yet this week — check back soon.
          </p>
        ) : (
          <ol className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {movers.map(({ agent, events }, index) => (
              <li key={agent.id}>
                <Link
                  href={`/agents/${agent.slug}`}
                  className="block h-full rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-sm dark:border-ink-700 dark:bg-ink-900"
                >
                  <span className="flex items-center justify-between">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-bold text-white">
                      {agent.name.charAt(0)}
                    </span>
                    <span className="text-xs font-semibold text-ink-400">#{index + 1}</span>
                  </span>
                  <span className="mt-3 block truncate text-sm font-semibold text-ink-950 dark:text-white">
                    {agent.name}
                  </span>
                  <span className="mt-1 flex items-center gap-1 text-xs text-emerald-600 dark:text-emerald-400">
                    <Activity className="h-3.5 w-3.5" /> {events} event{events === 1 ? "" : "s"}
                  </span>
                </Link>
              </li>
            ))}
          </ol>
        )}
      </section>

      {/* By category */}
      <section className="mt-12">
        <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Category leaders</h2>
        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {categories.map((category) => (
            <div key={category.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <Link
                href={`/categories/${category.slug}`}
                className="text-sm font-semibold text-ink-950 dark:text-white hover:text-brand-700"
              >
                {category.name}
              </Link>
              <ol className="mt-3 space-y-2">
                {category.agents.length === 0 && (
                  <li className="text-xs text-ink-400">No agents yet</li>
                )}
                {category.agents.map((agent, index) => (
                  <li key={agent.id}>
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="flex items-center gap-2 text-xs text-ink-600 dark:text-ink-300 hover:text-brand-700"
                    >
                      <span className="text-ink-300">{index + 1}.</span>
                      <span className="min-w-0 flex-1 truncate">{agent.name}</span>
                      <span className="font-medium text-ink-800 dark:text-ink-200">
                        {agent.ratingAverage.toFixed(1)}★
                      </span>
                    </Link>
                  </li>
                ))}
              </ol>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
