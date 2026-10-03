type TrustInput = {
  riskScore: number | null;
  ratingAverage: number;
  ratingCount: number;
  downloads: number;
  verified: boolean;
  evalPassRate?: number | null;
};

export function trustScore(agent: TrustInput): number {
  const riskPart = agent.riskScore == null ? 50 : Math.max(0, 100 - agent.riskScore);
  const ratingPart =
    agent.ratingCount > 0 ? (agent.ratingAverage / 5) * 100 : 55;
  const installsPart = Math.min(100, (Math.log10(agent.downloads + 1) / 5) * 100);
  const verifiedPart = agent.verified ? 100 : 62;

  let score: number;
  if (agent.evalPassRate == null) {
    score = riskPart * 0.35 + ratingPart * 0.3 + installsPart * 0.15 + verifiedPart * 0.2;
  } else {
    const evalPart = Math.max(0, Math.min(1, agent.evalPassRate)) * 100;
    score =
      riskPart * 0.3 +
      ratingPart * 0.28 +
      installsPart * 0.12 +
      verifiedPart * 0.18 +
      evalPart * 0.12;
  }
  return Math.round(Math.min(100, Math.max(0, score)));
}

export function trustLabel(score: number): { label: string; classes: string } {
  if (score >= 85) return { label: "Excellent", classes: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-300 dark:border-emerald-500/30" };
  if (score >= 70) return { label: "Great", classes: "bg-brand-50 text-brand-700 border-brand-200 dark:bg-brand-500/15 dark:text-brand-300 dark:border-brand-500/30" };
  if (score >= 50) return { label: "Fair", classes: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-500/15 dark:text-amber-300 dark:border-amber-500/30" };
  return { label: "Developing", classes: "bg-ink-50 text-ink-600 border-ink-200 dark:bg-ink-800 dark:text-ink-300 dark:border-ink-700" };
}
