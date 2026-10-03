import type { Metadata } from "next";
import Link from "next/link";
import { Boxes, Check, Download, Layers, Minus, Star } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatCompactNumber, cn } from "@/lib/utils";

export const metadata: Metadata = {
  title: "Stack builder",
  description: "Pick skills and MCP servers and find agents that fit your stack.",
};

function parseList(value: unknown): string[] {
  if (typeof value !== "string" || !value.trim()) return [];
  return [...new Set(value.split(",").map((part) => part.trim()).filter(Boolean))].slice(0, 8);
}

export default async function StackBuilderPage(props: PageProps<"/stack">) {
  const searchParams = await props.searchParams;
  const selectedSkills = parseList(searchParams.skills);
  const selectedMcp = parseList(searchParams.mcp);

  const [allSkills, allMcp] = await Promise.all([
    prisma.skill.findMany({ orderBy: { installs: "desc" }, select: { slug: true, name: true, verified: true } }),
    prisma.mcpServer.findMany({ orderBy: { installs: "desc" }, select: { slug: true, name: true, verified: true } }),
  ]);

  const hasSelection = selectedSkills.length + selectedMcp.length > 0;

  const candidates = hasSelection
    ? await prisma.agent.findMany({
        where: {
          status: "PUBLISHED",
          OR: [
            ...(selectedSkills.length ? [{ skills: { some: { slug: { in: selectedSkills } } } }] : []),
            ...(selectedMcp.length ? [{ mcpServers: { some: { slug: { in: selectedMcp } } } }] : []),
          ],
        },
        include: {
          category: { select: { name: true, slug: true } },
          skills: { select: { slug: true } },
          mcpServers: { select: { slug: true } },
        },
      })
    : [];

  const suggestions = candidates
    .map((agent) => {
      const skillHits = agent.skills.filter((s) => selectedSkills.includes(s.slug)).length;
      const mcpHits = agent.mcpServers.filter((m) => selectedMcp.includes(m.slug)).length;
      return { agent, skillHits, mcpHits, hits: skillHits + mcpHits };
    })
    .sort((a, b) => b.hits - a.hits || b.agent.downloads - a.agent.downloads);

  const cellHref = (type: "skill" | "mcp", slug: string, active: boolean) => {
    const nextSkills = type === "skill"
      ? active ? selectedSkills.filter((s) => s !== slug) : [...selectedSkills, slug]
      : selectedSkills;
    const nextMcp = type === "mcp"
      ? active ? selectedMcp.filter((s) => s !== slug) : [...selectedMcp, slug]
      : selectedMcp;
    const params = new URLSearchParams();
    if (nextSkills.length) params.set("skills", nextSkills.join(","));
    if (nextMcp.length) params.set("mcp", nextMcp.join(","));
    const qs = params.toString();
    return `/stack${qs ? `?${qs}` : ""}`;
  };

  const chip = (active: boolean) =>
    cn(
      "rounded-full border px-3 py-1 text-xs font-medium transition",
      active
        ? "border-brand-500 bg-brand-600 text-white"
        : "border-ink-200 bg-white text-ink-600 hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-300 dark:hover:border-brand-500 dark:hover:text-brand-300"
    );

  const rows = [
    ...selectedSkills.map((slug) => ({
      key: `skill:${slug}`,
      type: "skill" as const,
      slug,
      name: allSkills.find((s) => s.slug === slug)?.name ?? slug,
    })),
    ...selectedMcp.map((slug) => ({
      key: `mcp:${slug}`,
      type: "mcp" as const,
      slug,
      name: allMcp.find((s) => s.slug === slug)?.name ?? slug,
    })),
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="max-w-2xl">
        <p className="eyebrow mb-3 text-brand-700 dark:text-brand-300">No. 07 — Composed works</p>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold uppercase tracking-wide text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
          <Layers className="h-3.5 w-3.5" /> Stack builder
        </span>
        <h1 className="mt-4 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Build your stack
        </h1>
        <p className="mt-2 text-sm leading-6 text-ink-500 dark:text-ink-400">
          Pick the skills and MCP servers your team already relies on — we will surface agents
          that plug into the same stack and show exactly how they line up.
        </p>
      </div>

      <div className="mt-8 space-y-4">
        <section>
          <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-ink-400">
            <Boxes className="h-3.5 w-3.5" /> Skills
          </h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {allSkills.map((skill) => {
              const active = selectedSkills.includes(skill.slug);
              return (
                <Link key={skill.slug} href={cellHref("skill", skill.slug, active)} className={chip(active)}>
                  {skill.name}
                </Link>
              );
            })}
          </div>
        </section>

        <section>
          <h2 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-ink-400">
            <Boxes className="h-3.5 w-3.5" /> MCP servers
          </h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {allMcp.map((server) => {
              const active = selectedMcp.includes(server.slug);
              return (
                <Link key={server.slug} href={cellHref("mcp", server.slug, active)} className={chip(active)}>
                  {server.name}
                </Link>
              );
            })}
          </div>
        </section>

        <div className="flex flex-wrap items-center gap-3">
          <Link
            href="/stack"
            className="text-xs font-medium text-ink-400 transition hover:text-ink-600 dark:hover:text-ink-200"
          >
            Clear all
          </Link>
          <Link href="/browse" className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
            Or browse everything →
          </Link>
        </div>
      </div>

      {!hasSelection ? (
        <div className="mt-8 rounded-2xl border border-dashed border-ink-300 bg-ink-50 px-6 py-14 text-center dark:border-ink-700 dark:bg-ink-900">
          <p className="text-sm text-ink-500 dark:text-ink-400">
            Select at least one skill or MCP server above to see matching agents and a
            compatibility matrix.
          </p>
        </div>
      ) : (
        <div className="mt-10 grid gap-8 lg:grid-cols-[1fr_360px]">
          <section>
            <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
              {suggestions.length} matching agent{suggestions.length === 1 ? "" : "s"}
              <span className="ml-2 font-normal text-ink-400">ranked by stack overlap</span>
            </h2>

            {suggestions.length === 0 ? (
              <p className="mt-4 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-8 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
                No published agent uses this exact combination yet — try removing a chip or
                browsing the directory.
              </p>
            ) : (
              <ul className="mt-4 space-y-3">
                {suggestions.map(({ agent, skillHits, mcpHits, hits }) => (
                  <li key={agent.id}>
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="flex items-center justify-between gap-4 rounded-xl border border-ink-200 bg-white p-4 transition hover:border-brand-300 dark:border-ink-700 dark:bg-ink-900"
                    >
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-bold text-white">
                        {agent.name.charAt(0)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2 text-sm font-semibold text-ink-950 dark:text-white">
                          {agent.name}
                          {agent.verified && <Check className="h-3.5 w-3.5 text-brand-600" />}
                        </span>
                        <span className="mt-0.5 block truncate text-xs text-ink-500 dark:text-ink-400">
                          {agent.tagline} · {agent.category.name}
                        </span>
                      </span>
                      <span className="flex shrink-0 items-center gap-3 text-xs text-ink-500 dark:text-ink-400">
                        <span className="inline-flex items-center gap-1">
                          <Star className="h-3.5 w-3.5 text-amber-400" /> {agent.ratingAverage.toFixed(1)}
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Download className="h-3.5 w-3.5" /> {formatCompactNumber(agent.downloads)}
                        </span>
                        <span
                          title={`${skillHits} skill match${skillHits === 1 ? "" : "es"} · ${mcpHits} MCP match${mcpHits === 1 ? "" : "es"}`}
                          className="rounded-full bg-brand-50 px-2 py-0.5 font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300"
                        >
                          {hits}/{selectedSkills.length + selectedMcp.length}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h2 className="text-sm font-semibold text-ink-900 dark:text-ink-100">
              Compatibility matrix
            </h2>
            <div className="mt-4 overflow-x-auto rounded-xl border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900">
              <table className="w-full min-w-[320px] border-separate border-spacing-0 text-sm">
                <thead>
                  <tr>
                    <th className="border-b border-ink-100 p-2.5 text-left text-[11px] font-semibold uppercase tracking-wide text-ink-400 dark:border-ink-800">
                      Your picks
                    </th>
                    {suggestions.map(({ agent }) => (
                      <th
                        key={agent.id}
                        className="border-b border-ink-100 p-2.5 text-center text-[11px] font-semibold text-ink-600 dark:border-ink-800 dark:text-ink-300"
                        title={agent.name}
                      >
                        {agent.name.slice(0, 6)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.key}>
                      <td className="border-b border-ink-100 p-2.5 text-xs font-medium text-ink-700 dark:border-ink-800 dark:text-ink-300">
                        {row.name}
                        <span className="ml-1 text-[10px] uppercase text-ink-400">{row.type}</span>
                      </td>
                      {suggestions.map(({ agent }) => {
                        const has =
                          row.type === "skill"
                            ? agent.skills.some((s) => s.slug === row.slug)
                            : agent.mcpServers.some((s) => s.slug === row.slug);
                        return (
                          <td key={agent.id} className="border-b border-ink-100 p-2.5 text-center dark:border-ink-800">
                            {has ? (
                              <Check className="mx-auto h-4 w-4 text-emerald-500" />
                            ) : (
                              <Minus className="mx-auto h-4 w-4 text-ink-300 dark:text-ink-600" />
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs leading-5 text-ink-400">
              ✓ = agent declares that skill or MCP connection in its manifest. Click a chip above
              to adjust your stack.
            </p>
          </section>
        </div>
      )}
    </div>
  );
}
