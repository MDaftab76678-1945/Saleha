import type { PricingModel, RiskLevel, Agent } from "@prisma/client";

export const SITE_BASE = process.env.APP_URL ?? "http://localhost:3000";

export function siteUrl(path: string): string {
  return `${SITE_BASE}${path}`;
}

export function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

export function formatPrice(
  pricing: PricingModel,
  priceCents: number | null,
  currency = "usd"
): string {
  if (pricing === "FREE") return "Free";
  if (priceCents == null) return "Free";
  const amount = priceCents / 100;
  const symbol = currency === "usd" ? "$" : currency === "eur" ? "€" : "";
  const formatted = `${symbol}${amount.toFixed(amount % 1 === 0 ? 0 : 2)}`;
  return pricing === "SUBSCRIPTION" ? `${formatted}/mo` : formatted;
}

export function formatDate(date: Date): string {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

export function formatCompactNumber(value: number): string {
  return new Intl.NumberFormat("en-US", { notation: "compact" }).format(value);
}

export function slugify(input: string): string {
  return input
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
}

export const RISK_META: Record<RiskLevel, { label: string; classes: string }> = {
  LOW: { label: "Low risk", classes: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30" },
  MEDIUM: { label: "Medium risk", classes: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30" },
  HIGH: { label: "High risk", classes: "bg-red-50 text-red-700 border-red-200 dark:bg-red-500/15 dark:text-red-300 dark:border-red-500/30" },
};

export function agentCardSelect() {
  return {
    id: true,
    slug: true,
    name: true,
    tagline: true,
    pricing: true,
    priceCents: true,
    currency: true,
    downloads: true,
    ratingAverage: true,
    ratingCount: true,
    featured: true,
    verified: true,
    riskLevel: true,
    riskScore: true,
    evalPassRate: true,
    tags: true,
    status: true,
    createdAt: true,
    category: { select: { name: true, slug: true } },
    seller: { select: { id: true, name: true } },
    benchmarkResults: {
      select: {
        passRate: true,
        ranAt: true,
        suite: { select: { slug: true, name: true } },
      },
    },
  } as const;
}

export type AgentCardData = Pick<
  Agent,
  | "id"
  | "slug"
  | "name"
  | "tagline"
  | "pricing"
  | "priceCents"
  | "currency"
  | "downloads"
  | "ratingAverage"
  | "ratingCount"
  | "featured"
  | "verified"
  | "riskLevel"
  | "riskScore"
  | "evalPassRate"
  | "tags"
  | "status"
  | "createdAt"
> & {
  category: { name: string; slug: string };
  seller: { id: string; name: string };
  matchScore?: number;
  benchmarkResults: {
    passRate: number;
    ranAt: Date;
    suite: { slug: string; name: string };
  }[];
};

export function bestCertification(
  results: AgentCardData["benchmarkResults"] | undefined
) {
  if (!results || results.length === 0) return null;
  return results.reduce((best, result) =>
    result.passRate > best.passRate ? result : best
  );
}
