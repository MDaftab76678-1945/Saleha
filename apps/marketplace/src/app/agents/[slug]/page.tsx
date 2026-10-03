import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { stringify } from "yaml";
import {
  Award,
  BadgeCheck,
  Calendar,
  Download,
  ExternalLink,
  GitBranch,
  Play,
  Plug,
  ShieldAlert,
  Star,
  Tag,
  User,
  Zap,
} from "lucide-react";
import { CopyButton } from "@/components/CopyButton";
import { Markdownish } from "@/components/Markdownish";
import { RatingStars, RiskBadge, TrustBadge, AgentCard } from "@/components/AgentCard";
import { CompareToggle } from "@/components/Compare";
import { skillIcons } from "@/components/SkillIcon";
import { getAgentBySlug } from "@/lib/queries";
import { getSession } from "@/lib/auth";
import { formatDate, formatPrice, RISK_META, agentCardSelect, cn, siteUrl } from "@/lib/utils";
import { prisma } from "@/lib/db";
import { submitReviewAction, askQuestionAction, answerQuestionAction } from "./actions";

export async function generateMetadata(props: PageProps<"/agents/[slug]">): Promise<Metadata> {
  const params = await props.params;
  const agent = await getAgentBySlug(params.slug);
  if (!agent || agent.status !== "PUBLISHED") return { title: "Agent not found" };
  return {
    title: `${agent.name} — ${agent.tagline}`,
    description: agent.tagline,
  };
}

export default async function AgentDetailPage(props: PageProps<"/agents/[slug]">) {
  const params = await props.params;
  const searchParams = await props.searchParams;
  const agent = await getAgentBySlug(params.slug);
  if (!agent || agent.status !== "PUBLISHED") notFound();

  const session = await getSession();
  const [user, reviews, ownReview, ownPurchase, publishedQuestions, pendingQuestions, similar, evalHistory, certifications] =
    await Promise.all([
    Promise.resolve(session),
    prisma.review.findMany({
      where: { agentId: agent.id, status: "PUBLISHED" },
      orderBy: { createdAt: "desc" },
      include: { buyer: { select: { name: true } } },
    }),
    session
      ? prisma.review.findUnique({
          where: { buyerId_agentId: { buyerId: session.sub, agentId: agent.id } },
        })
      : Promise.resolve(null),
    session
      ? prisma.purchase.findFirst({
          where: { agentId: agent.id, buyerId: session.sub, status: "COMPLETED" },
        })
      : Promise.resolve(null),
    prisma.agentQuestion.findMany({
      where: { agentId: agent.id, status: "PUBLISHED" },
      orderBy: { createdAt: "desc" },
      include: { author: { select: { name: true } } },
    }),
    session && session.sub === agent.sellerId
      ? prisma.agentQuestion.findMany({
          where: { agentId: agent.id, status: "PENDING" },
          orderBy: { createdAt: "desc" },
          include: { author: { select: { name: true } } },
        })
      : Promise.resolve([]),
    prisma.agent.findMany({
      where: {
        status: "PUBLISHED",
        id: { not: agent.id },
        OR: [{ categoryId: agent.categoryId }, { skills: { some: { id: { in: agent.skills.map((s) => s.id) } } } }],
      },
      select: agentCardSelect(),
      orderBy: [{ downloads: "desc" }],
      take: 3,
    }),
    prisma.evalRun.findMany({
      where: { agentId: agent.id },
      orderBy: { createdAt: "desc" },
      take: 12,
      select: { passed: true, total: true, createdAt: true },
    }),
    prisma.benchmarkResult.findMany({
      where: { agentId: agent.id },
      orderBy: { ranAt: "desc" },
      select: {
        passed: true,
        total: true,
        passRate: true,
        trigger: true,
        ranAt: true,
        results: true,
        suite: { select: { slug: true, name: true } },
      },
    }),
  ]);

  const bestCertification = certifications.length
    ? certifications.reduce((best, row) => (row.passRate > best.passRate ? row : best))
    : null;

  const ownsAgent = user?.sub === agent.sellerId;
  const canReview = Boolean(user && !ownsAgent && ownPurchase && !ownReview);
  const reviewPending = ownReview?.status === "PENDING";
  const reviewNotice = typeof searchParams.review === "string" ? searchParams.review : null;
  const askNotice = typeof searchParams.ask === "string" ? searchParams.ask : null;
  const manifest = agent.manifest as Record<string, unknown> | null;
  const manifestYaml = manifest ? stringify(manifest, { indent: 2 }) : null;
  const demo = agent.demo as
    | { input?: string; output?: string; sandbox?: { command?: string; args?: string[] } }
    | null;
  const assessment = agent.riskAssessments[0];
  const findings = (assessment?.findings ?? {}) as {
    permissions?: string[];
    networkAccess?: string;
    dataAccess?: string;
  };

  const buyHref = `/checkout/${agent.slug}`;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href="/browse" className="hover:text-ink-900 dark:hover:text-ink-50">
          Browse
        </Link>
        <span aria-hidden>/</span>
        <Link href={`/categories/${agent.category.slug}`} className="hover:text-ink-900 dark:hover:text-ink-50">
          {agent.category.name}
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">{agent.name}</span>
      </nav>

      {/* Header */}
      <header className="anim-fade-up mt-6 flex flex-col gap-6 border-b border-ink-200 dark:border-ink-700 pb-8 lg:flex-row lg:items-start lg:justify-between">
        <div className="flex gap-4">
          <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-xl font-bold text-white shadow-lg shadow-brand-200">
            {agent.name.charAt(0)}
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">{agent.name}</h1>
              {agent.verified && (
                <span className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300">
                  <BadgeCheck className="h-3.5 w-3.5" /> Verified
                </span>
              )}
              <RiskBadge level={agent.riskLevel} />
              {agent.evalPassRate != null && (
                <span
                  title={`Eval pass rate: ${Math.round(agent.evalPassRate * 100)}% (latest harness run)`}
                  className="inline-flex items-center rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
                >
                  Evals {Math.round(agent.evalPassRate * 100)}%
                </span>
              )}
              {bestCertification && (
                <span
                  title={`Verified pass-rate: ${Math.round(bestCertification.passRate * 100)}% — ${bestCertification.suite.name} benchmark (last run ${formatDate(bestCertification.ranAt)}, trigger ${bestCertification.trigger})`}
                  className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
                >
                  <BadgeCheck className="h-3.5 w-3.5" /> Verified pass-rate{" "}
                  {Math.round(bestCertification.passRate * 100)}%
                </span>
              )}
              {evalHistory.length >= 2 && (
                <span
                  title={`Eval history (oldest → newest): ${evalHistory
                    .slice()
                    .reverse()
                    .map((r) => `${Math.round((r.passed / r.total) * 100)}%`)
                    .join(", ")}`}
                  className="inline-flex items-center gap-1 rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
                >
                  <svg width="46" height="14" viewBox="0 0 46 14" aria-hidden>
                    <polyline
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      points={evalHistory
                        .slice()
                        .reverse()
                        .map((r, i, all) => {
                          const x = all.length === 1 ? 23 : (i / (all.length - 1)) * 44 + 1;
                          const y = 13 - ((r.passed / Math.max(1, r.total)) * 11 + 1);
                          return `${x.toFixed(1)},${y.toFixed(1)}`;
                        })
                        .join(" ")}
                    />
                  </svg>
                  n={evalHistory.length}
                </span>
              )}
              <TrustBadge
                size="md"
                agent={{
                  riskScore: agent.riskScore,
                  ratingAverage: agent.ratingAverage,
                  ratingCount: agent.ratingCount,
                  downloads: agent.downloads,
                  verified: agent.verified,
                  evalPassRate: agent.evalPassRate,
                }}
              />
            </div>
            <p className="mt-1 max-w-2xl text-sm leading-6 text-ink-600 dark:text-ink-300">{agent.tagline}</p>
            <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-ink-500 dark:text-ink-400">
              <RatingStars average={agent.ratingAverage} count={agent.ratingCount} size="md" />
              <span className="flex items-center gap-1.5">
                <Download className="h-4 w-4" />
                {agent.downloads.toLocaleString()} installs
              </span>
              <span className="flex items-center gap-1.5">
                <GitBranch className="h-4 w-4" />v{agent.version}
              </span>
              <Link
                href={`/sellers/${agent.seller.id}`}
                className="flex items-center gap-1.5 hover:text-ink-900 dark:hover:text-ink-50"
              >
                <User className="h-4 w-4" />
                {agent.seller.name}
              </Link>
            </div>
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-3">
          <CompareToggle slug={agent.slug} name={agent.name} />
          <div className="text-right">
            <p className="text-2xl font-semibold text-ink-950 dark:text-white">
              {formatPrice(agent.pricing, agent.priceCents, agent.currency)}
            </p>
            {agent.pricing === "SUBSCRIPTION" && (
              <p className="text-xs text-ink-500 dark:text-ink-400">billed monthly, cancel anytime</p>
            )}
          </div>
          {ownPurchase ? (
            <Link
              href="/dashboard/purchases"
              className="rounded-lg border border-emerald-300 bg-emerald-50 px-5 py-2.5 text-sm font-semibold text-emerald-700 transition hover:bg-emerald-100"
            >
              ✓ Owned — open dashboard
            </Link>
          ) : (
            <Link
              href={buyHref}
              className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
            >
              {agent.pricing === "FREE" ? "Get started free" : "Buy license"}
            </Link>
          )}
        </div>
      </header>

      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@type": "SoftwareApplication",
            name: agent.name,
            description: agent.tagline,
            applicationCategory: "BusinessApplication",
            operatingSystem: agent.manifest ? String((agent.manifest as { runtime?: string }).runtime ?? "any") : "any",
            softwareVersion: agent.version,
            url: siteUrl(`/agents/${agent.slug}`),
            offers: {
              "@type": "Offer",
              price: agent.pricing === "FREE" ? "0" : String(((agent.priceCents ?? 0) / 100).toFixed(2)),
              priceCurrency: agent.currency.toUpperCase(),
            },
            author: { "@type": "Person", name: agent.seller.name },
            aggregateRating:
              agent.ratingCount > 0
                ? {
                    "@type": "AggregateRating",
                    ratingValue: agent.ratingAverage,
                    reviewCount: agent.ratingCount,
                    bestRating: 5,
                  }
                : undefined,
          }),
        }}
      />

      <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_320px]">
        {/* Main */}
        <div className="min-w-0 space-y-10">
          {/* Install */}
          <section className="rounded-xl border border-ink-800 bg-ink-950 p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="min-w-0">
                <p className="text-xs font-medium uppercase tracking-wide text-ink-400">
                  Install
                </p>
                <code className="mt-1 block truncate font-mono text-sm text-emerald-300">
                  {agent.installCommand}
                </code>
              </div>
              <CopyButton text={agent.installCommand} />
            </div>
          </section>

          {/* Demo preview */}
          {demo?.input && (
            <section>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-ink-950 dark:text-white">
                <Play className="h-4 w-4 text-brand-600" /> See it in action
              </h2>
              <div className="mt-3 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700">
                <div className="border-b border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-4 py-2.5 text-xs font-medium text-ink-500 dark:text-ink-400">
                  Sandbox demo
                </div>
                <div className="space-y-3 bg-white dark:bg-ink-900 p-4 font-mono text-[13px] leading-6">
                  <p className="text-ink-400">
                    <span className="text-brand-600">❯ input:</span>{" "}
                    <span className="font-sans text-ink-700 dark:text-ink-300">{demo.input}</span>
                  </p>
                  <pre className="whitespace-pre-wrap font-mono text-ink-700 dark:text-ink-300">{demo.output}</pre>
                </div>
                <div className="flex items-center justify-between gap-3 border-t border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-4 py-2.5">
                  <code className="truncate font-mono text-xs text-ink-500 dark:text-ink-400">
                    {[demo.sandbox?.command, ...(demo.sandbox?.args ?? [])].join(" ")}
                  </code>
                  <Link
                    href={`/agents/${agent.slug}/playground`}
                    className="text-xs font-semibold text-brand-700 hover:underline dark:text-brand-300"
                  >
                    Run in sandbox →
                  </Link>
                </div>
              </div>
            </section>
          )}

          {/* Overview */}
          <section>
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Overview</h2>
            <Markdownish content={agent.description} />
          </section>

          {/* Skills & MCP */}
          {(agent.skills.length > 0 || agent.mcpServers.length > 0) && (
            <section>
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Capabilities</h2>
              <div className="mt-3 grid gap-6 sm:grid-cols-2">
                {agent.skills.length > 0 && (
                  <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
                      <Zap className="h-3.5 w-3.5 text-brand-600" /> Skills
                      <span className="font-normal text-ink-400">({agent.skills.length})</span>
                    </h3>
                    <ul className="mt-3 space-y-2.5">
                      {agent.skills.map((skill) => {
                        const Icon = skillIcons[skill.icon] ?? Zap;
                        return (
                          <li key={skill.id} className="flex items-start gap-3">
                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                              <Icon className="h-4 w-4" />
                            </span>
                            <span className="min-w-0">
                              <span className="flex items-center gap-1.5 text-sm font-medium text-ink-900 dark:text-ink-100">
                                {skill.name}
                                {skill.verified && (
                                  <BadgeCheck className="h-3.5 w-3.5 text-emerald-600" />
                                )}
                              </span>
                              <span className="block text-xs leading-5 text-ink-500 dark:text-ink-400">
                                {skill.tagline}
                              </span>
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                    <Link
                      href="/skills"
                      className="mt-4 inline-block text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
                    >
                      Browse all skills →
                    </Link>
                  </div>
                )}

                {agent.mcpServers.length > 0 && (
                  <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
                    <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
                      <Plug className="h-3.5 w-3.5 text-ink-700 dark:text-ink-300" /> MCP servers
                      <span className="font-normal text-ink-400">({agent.mcpServers.length})</span>
                    </h3>
                    <ul className="mt-3 space-y-2.5">
                      {agent.mcpServers.map((server) => (
                        <li key={server.id}>
                          <Link
                            href={`/mcp/${server.slug}`}
                            className="group flex items-start gap-3 rounded-lg p-1 -m-1 transition hover:bg-ink-50 dark:hover:bg-ink-800"
                          >
                            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-ink-100 dark:bg-ink-800 text-ink-700 dark:text-ink-300 group-hover:bg-ink-900 group-hover:text-white">
                              <Plug className="h-4 w-4" />
                            </span>
                            <span className="min-w-0">
                              <span className="flex items-center gap-1.5 text-sm font-medium text-ink-900 dark:text-ink-100 group-hover:text-brand-700">
                                {server.name}
                                <span className="rounded-full bg-ink-50 dark:bg-ink-800 px-1.5 py-0.5 font-mono text-[10px] uppercase text-ink-500 dark:text-ink-400">
                                  {server.transport}
                                </span>
                              </span>
                              <span className="block text-xs leading-5 text-ink-500 dark:text-ink-400">
                                {server.tagline}
                              </span>
                            </span>
                          </Link>
                        </li>
                      ))}
                    </ul>
                    <Link
                      href="/mcp"
                      className="mt-4 inline-block text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
                    >
                      Browse all MCP servers →
                    </Link>
                  </div>
                )}
              </div>
            </section>
          )}

          {/* Manifest */}
          {manifestYaml && (
            <section>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Manifest</h2>
                <CopyButton text={manifestYaml} label="Copy YAML" />
              </div>
              <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
                The validated <code className="font-mono text-xs">saleha.yaml</code> that powers
                this listing, CLI publishing and risk scoring.
              </p>
              <pre className="mt-3 overflow-x-auto rounded-xl border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 p-4 font-mono text-xs leading-6 text-ink-700 dark:text-ink-300">
                {manifestYaml}
              </pre>
            </section>
          )}

          {/* Security */}
          <section id="security">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-ink-950 dark:text-white">
              <ShieldAlert className="h-4 w-4 text-brand-600" /> Security report
            </h2>
            {agent.riskLevel && assessment ? (
              <div className="mt-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <span
                      className={cn(
                        "flex h-11 w-11 items-center justify-center rounded-full border text-sm font-bold",
                        RISK_META[agent.riskLevel].classes
                      )}
                    >
                      {assessment.score}
                    </span>
                    <div>
                      <p className={cn("text-sm font-semibold", RISK_META[agent.riskLevel].classes.split(" ")[1])}>
                        {RISK_META[agent.riskLevel].label}
                      </p>
                      <p className="text-xs text-ink-500 dark:text-ink-400">
                        Risk score {assessment.score}/100 · assessed {formatDate(assessment.createdAt)}
                      </p>
                    </div>
                  </div>
                  <span className="text-xs text-ink-500 dark:text-ink-400">
                    Scored automatically from the manifest at publish time.
                  </span>
                </div>

                <dl className="mt-5 grid gap-4 sm:grid-cols-3">
                  <div className="rounded-lg bg-ink-50 dark:bg-ink-800 p-3">
                    <dt className="text-xs font-medium text-ink-500 dark:text-ink-400">Permissions requested</dt>
                    <dd className="mt-1 text-sm font-semibold text-ink-900 dark:text-ink-100">
                      {findings.permissions?.length ?? 0}
                    </dd>
                    <dd className="mt-1 truncate font-mono text-[11px] text-ink-500 dark:text-ink-400">
                      {findings.permissions?.slice(0, 4).join(", ") || "none"}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-ink-50 dark:bg-ink-800 p-3">
                    <dt className="text-xs font-medium text-ink-500 dark:text-ink-400">Network access</dt>
                    <dd className="mt-1 text-sm font-semibold capitalize text-ink-900 dark:text-ink-100">
                      {findings.networkAccess ?? "unknown"}
                    </dd>
                  </div>
                  <div className="rounded-lg bg-ink-50 dark:bg-ink-800 p-3">
                    <dt className="text-xs font-medium text-ink-500 dark:text-ink-400">Data access</dt>
                    <dd className="mt-1 text-sm font-semibold capitalize text-ink-900 dark:text-ink-100">
                      {findings.dataAccess ?? "unknown"}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : (
              <p className="mt-2 text-sm text-ink-500 dark:text-ink-400">
                This listing has not been risk-assessed yet.
              </p>
            )}
          </section>

          {/* Q&A */}
          <section id="qa">
            <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
              Questions & answers{" "}
              <span className="text-sm font-normal text-ink-500 dark:text-ink-400">
                ({publishedQuestions.length})
              </span>
            </h2>

            {askNotice === "submitted" && (
              <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
                Thanks! Your question is waiting for the seller to answer — it will appear here
                once published.
              </div>
            )}

            {user && !ownsAgent && (
              <form action={askQuestionAction} className="mt-4 rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
                <input type="hidden" name="agentId" value={agent.id} />
                <label className="block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400">
                    Ask the seller a question
                  </span>
                  <textarea
                    name="question"
                    required
                    minLength={10}
                    maxLength={500}
                    rows={3}
                    placeholder="How does this handle rate limits? Which models are supported?"
                    className="w-full rounded-lg border border-ink-300 px-3 py-2.5 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                  />
                </label>
                <div className="mt-3 flex items-center justify-between gap-3">
                  <p className="text-xs text-ink-400">Questions are moderated via seller answers.</p>
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                  >
                    Ask question
                  </button>
                </div>
              </form>
            )}
            {!user && (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-4 text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
                <Link href="/login" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
                  Sign in
                </Link>{" "}
                to ask the seller a question.
              </p>
            )}

            {ownsAgent && pendingQuestions.length > 0 && (
              <div className="mt-4 space-y-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-amber-600 dark:text-amber-400">
                  Awaiting your answer ({pendingQuestions.length})
                </p>
                {pendingQuestions.map((qa) => (
                  <div key={qa.id} className="rounded-xl border border-amber-200 bg-amber-50/60 p-4 dark:border-amber-500/30 dark:bg-amber-500/10">
                    <p className="text-sm font-medium text-ink-900 dark:text-ink-100">{qa.question}</p>
                    <p className="mt-0.5 text-xs text-ink-500 dark:text-ink-400">
                      {qa.author.name} · {formatDate(qa.createdAt)}
                    </p>
                    <form action={answerQuestionAction} className="mt-3 flex flex-col gap-2 sm:flex-row">
                      <input type="hidden" name="questionId" value={qa.id} />
                      <input
                        name="answer"
                        required
                        minLength={5}
                        maxLength={2000}
                        placeholder="Write a public answer…"
                        className="flex-1 rounded-lg border border-ink-300 px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100"
                      />
                      <button
                        type="submit"
                        className="rounded-lg bg-ink-950 px-4 py-2 text-sm font-semibold text-white transition hover:bg-ink-800 dark:bg-brand-600 dark:hover:bg-brand-500"
                      >
                        Answer & publish
                      </button>
                    </form>
                  </div>
                ))}
              </div>
            )}

            {publishedQuestions.length === 0 ? (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 bg-ink-50 px-4 py-6 text-center text-sm text-ink-500 dark:border-ink-700 dark:bg-ink-900 dark:text-ink-400">
                No questions yet. Be the first to ask the seller anything.
              </p>
            ) : (
              <ul className="mt-4 space-y-4">
                {publishedQuestions.map((qa) => (
                  <li key={qa.id} className="rounded-xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900">
                    <div className="flex items-center gap-2">
                      <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                        {qa.author.name.charAt(0)}
                      </span>
                      <span className="text-sm font-medium text-ink-900 dark:text-ink-100">{qa.author.name}</span>
                      <span className="text-xs text-ink-400">{formatDate(qa.createdAt)}</span>
                    </div>
                    <p className="mt-2 text-sm font-semibold text-ink-900 dark:text-ink-100">{qa.question}</p>
                    {qa.answer && (
                      <div className="mt-3 rounded-lg bg-brand-50/70 p-3 dark:bg-brand-500/10">
                        <p className="text-xs font-semibold uppercase tracking-wide text-brand-700 dark:text-brand-300">
                          Seller replied {qa.answeredAt ? `· ${formatDate(qa.answeredAt)}` : ""}
                        </p>
                        <p className="mt-1 text-sm leading-6 text-ink-700 dark:text-ink-200">{qa.answer}</p>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Reviews */}
          <section id="reviews">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
                Reviews{" "}
                <span className="text-sm font-normal text-ink-500 dark:text-ink-400">({reviews.length})</span>
              </h2>
              {canReview && (
                <a
                  href="#write-review"
                  className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
                >
                  Write a review
                </a>
              )}
            </div>

            {reviewNotice === "submitted" && (
              <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
                Thanks! Your review has been submitted and is awaiting moderation.
              </div>
            )}
            {reviewNotice === "error" && (
              <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                Review must have a rating, a title of 3–120 characters and 10–2000 characters of
                feedback.
              </div>
            )}
            {reviewNotice === "unverified" && (
              <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
                Only verified purchases can leave a review.
              </div>
            )}
            {reviewPending && (
              <div className="mt-4 rounded-lg border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-4 py-3 text-sm text-ink-600 dark:text-ink-300">
                Your review is awaiting moderation — it will appear here once approved.
              </div>
            )}

            {canReview && (
              <form
                id="write-review"
                action={submitReviewAction}
                className="mt-4 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5"
              >
                <input type="hidden" name="agentId" value={agent.id} />
                <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Write a review</h3>
                <div className="mt-3 grid gap-3 sm:grid-cols-[140px_1fr]">
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400">Rating</span>
                    <select
                      name="rating"
                      defaultValue={5}
                      className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    >
                      {[5, 4, 3, 2, 1].map((n) => (
                        <option key={n} value={n}>
                          {n} star{n > 1 ? "s" : ""}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-sm">
                    <span className="mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400">Title</span>
                    <input
                      name="title"
                      required
                      minLength={3}
                      maxLength={120}
                      placeholder="Sums up your experience"
                      className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                    />
                  </label>
                </div>
                <label className="mt-3 block text-sm">
                  <span className="mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400">Feedback</span>
                  <textarea
                    name="body"
                    required
                    minLength={10}
                    maxLength={2000}
                    rows={4}
                    placeholder="What worked well? What would you improve?"
                    className="w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
                  />
                </label>
                <div className="mt-3 flex items-center justify-between gap-3">
                  <p className="flex items-center gap-1.5 text-xs text-ink-400">
                    <Star className="h-3.5 w-3.5" /> Verified purchases only · moderated before
                    publishing
                  </p>
                  <button
                    type="submit"
                    className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
                  >
                    Submit review
                  </button>
                </div>
              </form>
            )}

            {!canReview && user && !ownsAgent && !ownReview && !ownPurchase && (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-4 text-sm text-ink-500 dark:text-ink-400">
                Purchase this agent to unlock the review form.
              </p>
            )}

            {reviews.length === 0 ? (
              <p className="mt-3 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-8 text-center text-sm text-ink-500 dark:text-ink-400">
                No reviews yet. Purchased this agent? Be the first to review it.
              </p>
            ) : (
              <ul className="mt-4 space-y-4">
                {reviews.map((review) => (
                  <li key={review.id} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2">
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                          {review.buyer.name.charAt(0)}
                        </span>
                        <span className="text-sm font-medium text-ink-900 dark:text-ink-100">
                          {review.buyer.name}
                        </span>
                        <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                          Verified purchase
                        </span>
                      </div>
                      <RatingStars average={review.rating} count={1} />
                    </div>
                    <h3 className="mt-3 text-sm font-semibold text-ink-900 dark:text-ink-100">{review.title}</h3>
                    <p className="mt-1 text-sm leading-6 text-ink-600 dark:text-ink-300">{review.body}</p>
                    <p className="mt-2 text-xs text-ink-400">{formatDate(review.createdAt)}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Changelog */}
          {agent.versions.length > 0 && (
            <section>
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">Changelog</h2>
              <ol className="mt-3 space-y-3 border-l border-ink-200 dark:border-ink-700 pl-5">
                {agent.versions.map((version) => (
                  <li key={version.id} className="relative">
                    <span className="absolute -left-[26px] top-1.5 h-2 w-2 rounded-full bg-brand-500" />
                    <p className="text-sm font-semibold text-ink-900 dark:text-ink-100">
                      v{version.version}{" "}
                      <span className="font-normal text-ink-400">
                        {formatDate(version.createdAt)}
                      </span>
                    </p>
                    <p className="text-sm text-ink-600 dark:text-ink-300">{version.changelog}</p>
                  </li>
                ))}
              </ol>
            </section>
          )}

          {similar.length > 0 && (
            <section>
              <h2 className="text-lg font-semibold text-ink-950 dark:text-white">
                Similar agents
                <span className="ml-2 text-sm font-normal text-ink-400">
                  same category or skills
                </span>
              </h2>
              <div className="mt-4 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {similar.map((row) => (
                  <AgentCard key={row.id} agent={row} />
                ))}
              </div>
            </section>
          )}
        </div>

        {/* Sidebar */}
        <aside className="space-y-5 lg:sticky lg:top-24 lg:self-start">
          <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Seller</h3>
            <Link
              href={`/sellers/${agent.seller.id}`}
              className="mt-3 flex items-center gap-3 hover:opacity-80"
            >
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-600 text-sm font-bold text-white">
                {agent.seller.name.charAt(0)}
              </span>
              <span>
                <span className="block text-sm font-medium text-ink-900 dark:text-ink-100">
                  {agent.seller.name}
                </span>
                <span className="block text-xs text-ink-500 dark:text-ink-400">
                  Joined {formatDate(agent.seller.createdAt)}
                </span>
              </span>
            </Link>
            {agent.seller.website && (
              <a
                href={agent.seller.website}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
              >
                Website <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {agent.seller.bio && (
              <p className="mt-3 text-xs leading-5 text-ink-500 dark:text-ink-400">{agent.seller.bio}</p>
            )}
          </div>

          <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
            <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-100">Details</h3>
            <dl className="mt-3 space-y-2.5 text-sm">
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Category</dt>
                <dd>
                  <Link
                    href={`/categories/${agent.category.slug}`}
                    className="font-medium text-ink-900 dark:text-ink-100 hover:underline"
                  >
                    {agent.category.name}
                  </Link>
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">License</dt>
                <dd className="font-medium text-ink-900 dark:text-ink-100">
                  {(manifest?.license as string) ?? "See manifest"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Runtime</dt>
                <dd className="font-medium capitalize text-ink-900 dark:text-ink-100">
                  {(manifest?.runtime as string) ?? "—"}
                </dd>
              </div>
              <div className="flex justify-between gap-3">
                <dt className="text-ink-500 dark:text-ink-400">Updated</dt>
                <dd className="font-medium text-ink-900 dark:text-ink-100">{formatDate(agent.updatedAt)}</dd>
              </div>
            </dl>
            {agent.repoUrl && (
              <a
                href={agent.repoUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
              >
                <GitBranch className="h-3.5 w-3.5" /> Source repository
              </a>
            )}
          </div>

          {certifications.length > 0 && (
            <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <Award className="h-3.5 w-3.5 text-emerald-600" /> Benchmark certification
              </h3>
              <ul className="mt-3 space-y-2 text-sm">
                {certifications.map((row) => {
                  const cases = Array.isArray(row.results)
                    ? (row.results as Array<{ name?: string; passed?: boolean; by?: string }>)
                    : [];
                  return (
                    <li key={row.suite.slug}>
                      <div className="flex items-center justify-between gap-3">
                        <Link
                          href={`/benchmarks#${row.suite.slug}`}
                          className="truncate text-ink-700 dark:text-ink-300 hover:underline"
                        >
                          {row.suite.name}
                        </Link>
                        <span className="shrink-0 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300">
                          {Math.round(row.passRate * 100)}% · {row.passed}/{row.total}
                        </span>
                      </div>
                      {cases.length > 0 && (
                        <details className="mt-1 text-xs">
                          <summary className="cursor-pointer text-ink-400 hover:text-ink-600">
                            Case-by-case results
                          </summary>
                          <ul className="mt-1.5 space-y-1">
                            {cases.map((c, index) => (
                              <li
                                key={`${row.suite.slug}-case-${index}`}
                                className="flex items-center justify-between gap-2 rounded-md bg-ink-50 px-2 py-1 dark:bg-ink-800"
                              >
                                <span className="truncate text-ink-600 dark:text-ink-300">
                                  {c.passed ? "✓" : "✗"} {c.name ?? `Case ${index + 1}`}
                                </span>
                                <span className="shrink-0 font-mono text-[10px] text-ink-400">
                                  {c.by ?? ""}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </details>
                      )}
                    </li>
                  );
                })}
              </ul>
              <Link
                href="/benchmarks"
                className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
              >
                All benchmark suites <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          )}

          {agent.tags.length > 0 && (
            <div className="glass-card rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink-900 dark:text-ink-100">
                <Tag className="h-3.5 w-3.5" /> Tags
              </h3>
              <div className="mt-3 flex flex-wrap gap-2">
                {agent.tags.map((tag) => (
                  <Link
                    key={tag}
                    href={`/browse?q=${encodeURIComponent(tag)}`}
                    className="rounded-full border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 px-2.5 py-1 text-xs text-ink-600 dark:text-ink-300 hover:border-brand-300 hover:text-brand-700"
                  >
                    {tag}
                  </Link>
                ))}
              </div>
            </div>
          )}

          <p className="flex items-start gap-2 text-xs text-ink-400">
            <Calendar className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Listed {formatDate(agent.createdAt)} · Sales are handled by Saleha with buyer
            protection.
          </p>
        </aside>
      </div>
    </div>
  );
}
