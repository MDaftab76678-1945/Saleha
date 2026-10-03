import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { BadgeCheck, Box, Terminal, Zap } from "lucide-react";
import { prisma } from "@/lib/db";
import { formatCompactNumber, siteUrl } from "@/lib/utils";
import { CopyButton } from "@/components/CopyButton";
import { RiskBadge } from "@/components/AgentCard";
import { skillIcons } from "@/components/SkillIcon";

type Props = PageProps<"/skills/[slug]">;

export async function generateMetadata(props: Props): Promise<Metadata> {
  const params = await props.params;
  const skill = await prisma.skill.findUnique({ where: { slug: params.slug } });
  if (!skill) return { title: "Skill not found" };
  return { title: `${skill.name} — Skill`, description: skill.tagline };
}

export default async function SkillDetailPage(props: Props) {
  const params = await props.params;
  const skill = await prisma.skill.findUnique({
    where: { slug: params.slug },
    include: {
      agents: {
        where: { status: "PUBLISHED" },
        select: {
          id: true,
          slug: true,
          name: true,
          tagline: true,
          riskLevel: true,
          verified: true,
          ratingAverage: true,
          downloads: true,
        },
        orderBy: { downloads: "desc" },
      },
    },
  });
  if (!skill) notFound();

  const Icon = skillIcons[skill.icon] ?? Zap;
  const manifestSnippet = `skills:\n  - ${skill.slug}`;
  const related = await prisma.skill.findMany({
    where: { id: { not: skill.id }, runtime: skill.runtime },
    orderBy: { installs: "desc" },
    take: 4,
    select: { name: true, slug: true, tagline: true, icon: true },
  });

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 lg:px-8">
      <nav className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href="/skills" className="hover:text-ink-900 dark:hover:text-white">
          Skills
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">{skill.name}</span>
      </nav>

      <header className="anim-fade-up mt-6 flex flex-col gap-6 border-b border-ink-200 pb-8 dark:border-ink-700 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-4">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-lg shadow-brand-200">
            <Icon className="h-7 w-7" />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
                {skill.name}
              </h1>
              {skill.verified && (
                <span className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
                  <BadgeCheck className="h-3.5 w-3.5" /> Verified
                </span>
              )}
              <span className="rounded-full border border-ink-200 bg-ink-50 px-2 py-0.5 font-mono text-xs capitalize text-ink-600 dark:border-ink-700 dark:bg-ink-800 dark:text-ink-300">
                {skill.runtime}
              </span>
            </div>
            <p className="mt-1 max-w-2xl text-sm leading-6 text-ink-600 dark:text-ink-300">
              {skill.tagline}
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-ink-500 dark:text-ink-400">
              <span className="inline-flex items-center gap-1.5">
                <Terminal className="h-4 w-4" />
                {formatCompactNumber(skill.installs)} installs
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Box className="h-4 w-4" />
                {skill.agents.length} agent{skill.agents.length === 1 ? "" : "s"} using it
              </span>
            </div>
          </div>
        </div>
      </header>

      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            name: skill.name,
            description: skill.tagline,
            applicationCategory: "DeveloperApplication",
            url: siteUrl(`/skills/${skill.slug}`),
            offers: { "@type": "Offer", price: "0", priceCurrency: "usd" },
          }),
        }}
      />

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-8">
          <section>
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">About</h2>
            <p className="mt-2 text-sm leading-7 text-ink-600 dark:text-ink-300">
              {skill.description}
            </p>
          </section>

          <section>
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
              Agents using this skill{" "}
              <span className="text-sm font-normal text-ink-500 dark:text-ink-400">
                ({skill.agents.length})
              </span>
            </h2>
            {skill.agents.length === 0 ? (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-6 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
                No published agents use this skill yet.
              </p>
            ) : (
              <ul className="mt-3 space-y-3">
                {skill.agents.map((agent) => (
                  <li key={agent.id}>
                    <Link
                      href={`/agents/${agent.slug}`}
                      className="group flex items-start gap-3 rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-bold text-white">
                        {agent.name.charAt(0)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-ink-950 group-hover:text-brand-700 dark:text-white dark:group-hover:text-brand-300">
                            {agent.name}
                          </span>
                          <RiskBadge level={agent.riskLevel} />
                        </span>
                        <span className="mt-0.5 block truncate text-xs text-ink-500 dark:text-ink-400">
                          {agent.tagline}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {related.length > 0 && (
            <section>
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
                Related skills
              </h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                {related.map((item) => {
                  const RelatedIcon = skillIcons[item.icon] ?? Zap;
                  return (
                    <Link
                      key={item.slug}
                      href={`/skills/${item.slug}`}
                      className="group flex items-start gap-3 rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
                    >
                      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                        <RelatedIcon className="h-4 w-4" />
                      </span>
                      <span className="min-w-0">
                        <span className="block text-sm font-medium text-ink-900 group-hover:text-brand-700 dark:text-ink-100 dark:group-hover:text-brand-300">
                          {item.name}
                        </span>
                        <span className="block truncate text-xs text-ink-500 dark:text-ink-400">
                          {item.tagline}
                        </span>
                      </span>
                    </Link>
                  );
                })}
              </div>
            </section>
          )}
        </div>

        <aside className="space-y-5 lg:sticky lg:top-24 lg:self-start">
          <div className="rounded-xl border border-ink-800 bg-ink-950 p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium uppercase tracking-wide text-ink-400">
                  Declare in manifest
                </p>
                <code className="mt-1 block whitespace-pre font-mono text-xs leading-5 text-emerald-300">
                  {manifestSnippet}
                </code>
              </div>
              <CopyButton text={manifestSnippet} />
            </div>
          </div>

          <div className="rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
            <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Skill details</h3>
            <dl className="mt-3 space-y-2.5 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Runtime</dt>
                <dd className="font-mono font-medium capitalize text-ink-900 dark:text-ink-100">
                  {skill.runtime}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Installs</dt>
                <dd className="font-medium text-ink-900 dark:text-ink-100">
                  {formatCompactNumber(skill.installs)}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Verified</dt>
                <dd className="font-medium text-ink-900 dark:text-ink-100">
                  {skill.verified ? "Yes" : "No"}
                </dd>
              </div>
            </dl>
          </div>
        </aside>
      </div>
    </div>
  );
}
