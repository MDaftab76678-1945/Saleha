import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BadgeCheck, Columns3, ShieldAlert, Star } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatCompactNumber, formatPrice, RISK_META, cn } from "@/lib/utils";
import { trustLabel, trustScore } from "@/lib/trust";
import { RatingStars } from "@/components/AgentCard";

export const metadata: Metadata = {
  title: "Compare agents",
  description: "Compare up to three marketplace agents side by side.",
};

export default async function ComparePage(props: PageProps<"/compare">) {
  const searchParams = await props.searchParams;
  const slugs = (["a", "b", "c"] as const)
    .map((key) => (typeof searchParams[key] === "string" ? (searchParams[key] as string) : ""))
    .filter(Boolean)
    .slice(0, 3);

  const agents =
    slugs.length > 0
      ? await prisma.agent.findMany({
          where: { slug: { in: slugs }, status: "PUBLISHED" },
          include: {
            category: true,
            seller: { select: { name: true } },
            skills: { select: { slug: true, name: true } },
            mcpServers: { select: { slug: true, name: true } },
            riskAssessments: { orderBy: { createdAt: "desc" }, take: 1 },
          },
        })
      : [];
  const ordered = slugs
    .map((slug) => agents.find((agent) => agent.slug === slug))
    .filter((agent): agent is NonNullable<typeof agent> => Boolean(agent));

  const manifest = (agent: (typeof ordered)[number]) =>
    (agent.manifest ?? null) as Record<string, unknown> | null;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
            <Columns3 className="h-5 w-5 text-brand-600" /> Compare agents
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Up to three listings, side by side. Use the “Compare” button on any card to build
            your set.
          </p>
        </div>
        <Link href="/browse" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
          Browse more agents
        </Link>
      </div>

      {ordered.length === 0 ? (
        <div className="mt-8 rounded-2xl border border-dashed border-ink-300 bg-ink-50 px-6 py-14 text-center dark:border-ink-700 dark:bg-ink-900">
          <p className="text-sm text-ink-500 dark:text-ink-400">
            Nothing selected yet. Open the{" "}
            <Link href="/browse" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              browse page
            </Link>{" "}
            and tap “Compare” on two or three cards, or start from a listing you like.
          </p>
          <div className="mt-5 flex flex-wrap justify-center gap-3">
            {["ledger-lock", "inbox-zero-hero", "clausehawk"].map((slug) => (
              <Link
                key={slug}
                href={`/compare?a=${slug}`}
                className="rounded-lg border border-ink-300 bg-white px-3 py-2 text-sm font-medium text-ink-700 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-600 dark:bg-ink-900 dark:text-ink-200"
              >
                Start with {slug}
              </Link>
            ))}
          </div>
        </div>
      ) : (
        <div className="mt-8 overflow-x-auto">
          <table className="w-full min-w-[640px] border-separate border-spacing-0 text-sm">
            <thead>
              <tr>
                <th className="w-44 border-b border-ink-200 p-3 text-left text-xs font-semibold uppercase tracking-wide text-ink-400 dark:border-ink-700">
                  Listing
                </th>
                {ordered.map((agent) => (
                  <th key={agent.id} className="border-b border-ink-200 p-3 text-left align-bottom dark:border-ink-700">
                    <Link href={`/agents/${agent.slug}`} className="group block">
                      <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-bold text-white shadow-md shadow-brand-200">
                        {agent.name.charAt(0)}
                      </span>
                      <span className="mt-2 flex items-center gap-1.5 text-base font-semibold text-ink-950 group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
                        {agent.name}
                        {agent.verified && <BadgeCheck className="h-4 w-4 text-brand-600" />}
                      </span>
                      <span className="mt-0.5 block max-w-56 truncate text-xs font-normal text-ink-500 dark:text-ink-400">
                        {agent.tagline}
                      </span>
                    </Link>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <Row label="Price">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 font-semibold text-ink-900 dark:border-ink-800 dark:text-ink-100">
                    {formatPrice(agent.pricing, agent.priceCents, agent.currency)}
                  </td>
                ))}
              </Row>
              <Row label="Trust score">
                {ordered.map((agent) => {
                  const score = trustScore({
                    riskScore: agent.riskScore,
                    ratingAverage: agent.ratingAverage,
                    ratingCount: agent.ratingCount,
                    downloads: agent.downloads,
                    verified: agent.verified,
                    evalPassRate: agent.evalPassRate,
                  });
                  const meta = trustLabel(score);
                  return (
                    <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                      <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-semibold", meta.classes)}>
                        {score} · {meta.label}
                      </span>
                    </td>
                  );
                })}
              </Row>
              <Row label="Rating">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    <RatingStars average={agent.ratingAverage} count={agent.ratingCount} size="md" />
                  </td>
                ))}
              </Row>
              <Row label="Risk">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    {agent.riskLevel ? (
                      <span className={cn("inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium", RISK_META[agent.riskLevel].classes)}>
                        {RISK_META[agent.riskLevel].label}
                        {agent.riskScore != null && ` · ${agent.riskScore}`}
                      </span>
                    ) : (
                      <span className="text-ink-400">Not assessed</span>
                    )}
                  </td>
                ))}
              </Row>
              <Row label="Installs">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 text-ink-700 dark:border-ink-800 dark:text-ink-300">
                    {formatCompactNumber(agent.downloads)}
                  </td>
                ))}
              </Row>
              <Row label="Category">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    <Link href={`/categories/${agent.category.slug}`} className="text-brand-700 hover:underline dark:text-brand-300">
                      {agent.category.name}
                    </Link>
                  </td>
                ))}
              </Row>
              <Row label="Runtime">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 font-mono capitalize text-ink-700 dark:border-ink-800 dark:text-ink-300">
                    {String(manifest(agent)?.runtime ?? "—")}
                  </td>
                ))}
              </Row>
              <Row label="License">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 text-ink-700 dark:border-ink-800 dark:text-ink-300">
                    {String(manifest(agent)?.license ?? "—")}
                  </td>
                ))}
              </Row>
              <Row label="Skills">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    <div className="flex flex-wrap gap-1.5">
                      {agent.skills.length === 0 && <span className="text-ink-400">—</span>}
                      {agent.skills.map((skill) => (
                        <Link
                          key={skill.slug}
                          href={`/skills/${skill.slug}`}
                          className="rounded-full bg-ink-50 px-2 py-0.5 text-[11px] text-ink-600 hover:text-brand-700 dark:bg-ink-800 dark:text-ink-300"
                        >
                          {skill.name}
                        </Link>
                      ))}
                    </div>
                  </td>
                ))}
              </Row>
              <Row label="MCP servers">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    <div className="flex flex-wrap gap-1.5">
                      {agent.mcpServers.length === 0 && <span className="text-ink-400">—</span>}
                      {agent.mcpServers.map((server) => (
                        <Link
                          key={server.slug}
                          href={`/mcp/${server.slug}`}
                          className="rounded-full bg-ink-50 px-2 py-0.5 text-[11px] text-ink-600 hover:text-brand-700 dark:bg-ink-800 dark:text-ink-300"
                        >
                          {server.name}
                        </Link>
                      ))}
                    </div>
                  </td>
                ))}
              </Row>
              <Row label="Security">
                {ordered.map((agent) => (
                  <td key={agent.id} className="border-b border-ink-100 p-3 dark:border-ink-800">
                    <Link href={`/agents/${agent.slug}#security`} className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
                      <ShieldAlert className="h-3.5 w-3.5" /> Report
                    </Link>
                  </td>
                ))}
              </Row>
              <Row label="">
                {ordered.map((agent) => (
                  <td key={agent.id} className="p-3">
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-brand-700"
                    >
                      View listing <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </td>
                ))}
              </Row>
            </tbody>
          </table>
        </div>
      )}

      {ordered.length > 0 && ordered.length < 3 && (
        <p className="mt-6 flex items-center gap-1.5 text-xs text-ink-400">
          <Star className="h-3.5 w-3.5" /> Add {3 - ordered.length} more from the browse page —
          selections are kept in your browser.
        </p>
      )}

      {ordered.length > 1 && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-brand-200 bg-brand-50 px-5 py-4 dark:border-brand-500/30 dark:bg-brand-500/10">
          <p className="text-sm text-brand-900 dark:text-brand-100">
            Run these agents as one pipeline — each step&apos;s output feeds the next.
          </p>
          <Link
            href={`/compose?agents=${ordered.map((agent) => agent.slug).join(",")}`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
          >
            Orchestrate <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      )}
    </div>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <tr>
      <th className="border-b border-ink-100 p-3 text-left align-top text-xs font-semibold uppercase tracking-wide text-ink-400 dark:border-ink-800">
        {label}
      </th>
      {children}
    </tr>
  );
}
