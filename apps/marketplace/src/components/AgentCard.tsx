import { ArrowRight, BadgeCheck, Download, Star, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { CompareToggle } from "@/components/Compare";
import { trustLabel, trustScore } from "@/lib/trust";
import { formatCompactNumber, formatPrice, RISK_META, cn, bestCertification, type AgentCardData } from "@/lib/utils";

export function RatingStars({
  average,
  count,
  size = "sm",
}: {
  average: number;
  count: number;
  size?: "sm" | "md";
}) {
  const starSize = size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4";
  return (
    <span className="flex items-center gap-1 text-xs text-ink-500 dark:text-ink-400">
      <Star className={cn(starSize, "fill-amber-400 text-amber-400")} aria-hidden />
      <span className="font-medium text-ink-700 dark:text-ink-300">{average.toFixed(1)}</span>
      <span>({formatCompactNumber(count)})</span>
    </span>
  );
}

export function RiskBadge({
  level,
  stamp = false,
}: {
  level: AgentCardData["riskLevel"];
  stamp?: boolean;
}) {
  if (!level) return null;
  const meta = RISK_META[level];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium",
        stamp && "risk-stamp",
        meta.classes
      )}
    >
      {meta.label}
    </span>
  );
}

export function TrustBadge({
  agent,
  size = "sm",
}: {
  agent: {
    riskScore: number | null;
    ratingAverage: number;
    ratingCount: number;
    downloads: number;
    verified: boolean;
    evalPassRate?: number | null;
  };
  size?: "sm" | "md";
}) {
  const score = trustScore(agent);
  const meta = trustLabel(score);
  return (
    <span
      title={`Composite trust score: ${score}/100 (${meta.label})`}
      className={cn(
        "inline-flex items-center gap-1 rounded-full border font-semibold",
        size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs",
        meta.classes
      )}
    >
      <ShieldCheck className={size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5"} />
      {score}
    </span>
  );
}

export function PriceTag({
  pricing,
  priceCents,
  currency,
  className,
}: {
  pricing: AgentCardData["pricing"];
  priceCents: AgentCardData["priceCents"];
  currency: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "text-sm font-semibold text-ink-950 dark:text-white",
        pricing === "FREE" && "text-emerald-700",
        className
      )}
    >
      {formatPrice(pricing, priceCents, currency)}
    </span>
  );
}

export function AgentCard({ agent }: { agent: AgentCardData }) {
  const certification = bestCertification(agent.benchmarkResults);
  return (
    <div className="relative h-full">
      <Link
        href={`/agents/${agent.slug}`}
        className="glass-card group relative flex h-full flex-col overflow-hidden rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
      >
      <span
        className="text-gradient-border pointer-events-none absolute inset-0 rounded-2xl opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        aria-hidden
      />
      <span
        className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-brand-100 dark:bg-brand-500/10 opacity-0 blur-2xl transition-opacity duration-500 group-hover:opacity-70"
        aria-hidden
      />
      <div className="relative flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 text-sm font-bold text-white shadow-sm shadow-brand-200 transition-transform duration-300 group-hover:scale-110">
            {agent.name.charAt(0)}
          </span>
          <div>
            <span className="flex items-center gap-1 text-sm font-semibold text-ink-950 dark:text-white">
              {agent.name}
              {agent.verified && (
                <BadgeCheck className="h-4 w-4 text-brand-600" aria-label="Verified" />
              )}
            </span>
            <span className="text-xs text-ink-500 dark:text-ink-400">{agent.category.name}</span>
          </div>
        </div>
        <PriceTag
          pricing={agent.pricing}
          priceCents={agent.priceCents}
          currency={agent.currency}
        />
      </div>

      <p className="relative mt-3 line-clamp-2 flex-1 text-sm leading-6 text-ink-600 dark:text-ink-300">
        {agent.tagline}
      </p>

      <div className="relative mt-4 flex flex-wrap items-center gap-3">
        <RatingStars average={agent.ratingAverage} count={agent.ratingCount} />
        <span className="flex items-center gap-1 text-xs text-ink-500 dark:text-ink-400">
          <Download className="h-3.5 w-3.5" aria-hidden />
          {formatCompactNumber(agent.downloads)}
        </span>
        <RiskBadge level={agent.riskLevel} stamp />
        {typeof agent.matchScore === "number" && (
          <span
            title={`Semantic match: ${(agent.matchScore * 100).toFixed(0)}%`}
            className="inline-flex items-center rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700 dark:border-brand-500/40 dark:bg-brand-500/15 dark:text-brand-300"
          >
            {Math.round(agent.matchScore * 100)}% match
          </span>
        )}
        <TrustBadge
          agent={{
            riskScore: agent.riskScore,
            ratingAverage: agent.ratingAverage,
            ratingCount: agent.ratingCount,
            downloads: agent.downloads,
            verified: agent.verified,
            evalPassRate: agent.evalPassRate,
          }}
        />
        {certification && (
          <span
            title={`Verified pass-rate: ${Math.round(certification.passRate * 100)}% — ${certification.suite.name} benchmark`}
            className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-300"
          >
            <BadgeCheck className="h-3 w-3" aria-hidden />
            {Math.round(certification.passRate * 100)}% pass-rate
          </span>
        )}
      </div>

      <span className="relative mt-3 inline-flex translate-x-0 items-center gap-1 text-xs font-semibold text-brand-700 opacity-0 transition-all duration-300 group-hover:translate-x-1 group-hover:opacity-100 dark:text-brand-300">
        View listing <ArrowRight className="h-3.5 w-3.5" aria-hidden />
      </span>
      </Link>
      <div className="absolute bottom-4 right-4 z-10">
        <CompareToggle slug={agent.slug} name={agent.name} />
      </div>
    </div>
  );
}
