import type { Metadata } from "next";
import Link from "next/link";
import { BadgeCheck, Search, Terminal, Zap } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatCompactNumber, cn } from "@/lib/utils";
import { skillIcons } from "@/components/SkillIcon";

export const metadata: Metadata = {
  title: "Skills",
  description: "Reusable capabilities agents on Saleha can install — browse the skill directory.",
};

export default async function SkillsPage(props: PageProps<"/skills">) {
  const searchParams = await props.searchParams;
  const q = typeof searchParams.q === "string" ? searchParams.q.trim() : "";
  const runtime = typeof searchParams.runtime === "string" ? searchParams.runtime : "";
  const verified = searchParams.verified === "1";

  const runtimes = await prisma.skill.groupBy({ by: ["runtime"], _count: true, orderBy: { runtime: "asc" } });

  const skills = await prisma.skill.findMany({
    where: {
      ...(q ? { OR: [{ name: { contains: q, mode: "insensitive" } }, { tagline: { contains: q, mode: "insensitive" } }] } : {}),
      ...(runtime ? { runtime } : {}),
      ...(verified ? { verified: true } : {}),
    },
    orderBy: { installs: "desc" },
    include: { _count: { select: { agents: true } } },
  });

  function chipHref(next: Record<string, string | null>) {
    const params = new URLSearchParams();
    const merged = { q: q || null, runtime: runtime || null, verified: verified ? "1" : null, ...next };
    for (const [key, value] of Object.entries(merged)) {
      if (value) params.set(key, value);
    }
    const qs = params.toString();
    return `/skills${qs ? `?${qs}` : ""}`;
  }

  const chipClass = (active: boolean) =>
    cn(
      "rounded-full border px-3 py-1 text-xs font-medium transition",
      active
        ? "border-brand-500 bg-brand-600 text-white"
        : "border-ink-200 bg-white text-ink-600 hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:border-brand-500 dark:hover:text-brand-300"
    );

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 05 — Capabilities index</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Search className="h-3.5 w-3.5" /> Skill directory
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Skills
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Skills are sandboxed, reusable capabilities an agent can install to extend what it can
          do — from PDF extraction to warehouse queries. Every skill declares its runtime,
          permissions and the agents that depend on it.
        </p>
      </div>

      <form method="get" className="mt-6 flex flex-wrap items-center gap-3">
        <input
          type="search"
          name="q"
          defaultValue={q}
          placeholder="Search skills…"
          className="w-64 rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-900 dark:text-ink-100"
        />
        <button
          type="submit"
          className="rounded-lg bg-ink-950 px-4 py-2 text-sm font-semibold text-white transition hover:bg-ink-800 dark:bg-brand-600 dark:hover:bg-brand-500"
        >
          Search
        </button>
      </form>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Link href={chipHref({ runtime: null })} className={chipClass(!runtime)}>
          All runtimes
        </Link>
        {runtimes.map((item) => (
          <Link
            key={item.runtime}
            href={chipHref({ runtime: item.runtime === runtime ? null : item.runtime })}
            className={chipClass(runtime === item.runtime)}
          >
            <span className="capitalize">{item.runtime}</span> ({item._count})
          </Link>
        ))}
        <Link href={chipHref({ verified: verified ? null : "1" })} className={chipClass(verified)}>
          Verified only
        </Link>
        {(q || runtime || verified) && (
          <Link href="/skills" className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
            Clear all
          </Link>
        )}
      </div>

      {skills.length === 0 ? (
        <p className="mt-8 rounded-2xl border border-dashed border-ink-300 bg-ink-50 px-4 py-10 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
          No skills match those filters.
        </p>
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {skills.map((skill) => {
            const Icon = skillIcons[skill.icon] ?? Zap;
            return (
              <Link
                key={skill.id}
                href={`/skills/${skill.slug}`}
                className="glass-card group relative overflow-hidden rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900"
              >
                <span className="absolute -right-8 -top-8 h-24 w-24 rounded-full bg-brand-50 opacity-0 blur-2xl transition duration-500 group-hover:opacity-100 dark:bg-brand-500/10" />
                <span className="relative flex items-start justify-between gap-3">
                  <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-md shadow-brand-200">
                    <Icon className="h-5 w-5" />
                  </span>
                  <span className="flex items-center gap-2 text-xs text-ink-400">
                    <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono capitalize dark:border-ink-700 dark:bg-ink-800 dark:text-ink-300">
                      {skill.runtime}
                    </span>
                    {skill.verified && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
                        <BadgeCheck className="h-3.5 w-3.5" /> Verified
                      </span>
                    )}
                  </span>
                </span>
                <span className="relative mt-4 block text-base font-semibold text-ink-950 group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
                  {skill.name}
                </span>
                <span className="relative mt-1 block text-sm leading-6 text-ink-500 dark:text-ink-400">
                  {skill.tagline}
                </span>
                <span className="relative mt-4 flex items-center justify-between border-t border-ink-100 pt-3 text-xs text-ink-500 dark:border-ink-800 dark:text-ink-400">
                  <span className="inline-flex items-center gap-1.5">
                    <Terminal className="h-3.5 w-3.5" />
                    {skill._count.agents} agent{skill._count.agents === 1 ? "" : "s"}
                  </span>
                  <span className="font-medium text-ink-600 dark:text-ink-300">
                    {formatCompactNumber(skill.installs)} installs
                  </span>
                </span>
              </Link>
            );
          })}
        </div>
      )}

      <div className="mt-10 rounded-2xl border border-ink-800 bg-gradient-to-r from-ink-950 to-ink-800 p-6 text-white dark:border-ink-700">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold">Build your own skill</h2>
            <p className="mt-1 text-sm text-ink-400">
              Ship a skill package with a manifest, attach it to your agent listing and reach
              every buyer on Saleha.
            </p>
          </div>
          <Link
            href="/dashboard/agents"
            className="shrink-0 rounded-lg bg-white px-4 py-2.5 text-sm font-semibold text-ink-950 transition hover:bg-brand-50"
          >
            Publish an agent
          </Link>
        </div>
      </div>
    </div>
  );
}
