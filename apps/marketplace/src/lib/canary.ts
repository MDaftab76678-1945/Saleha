import { prisma } from "@/lib/db";
import { runAgentEvals } from "@/lib/evals";
import { runBenchmarkSuite } from "@/lib/benchmarks";
import { audit } from "@/lib/audit";
import { logger } from "@/lib/logger";

export type CanaryResult = { swept: number; quarantined: string[]; certified: number };

const BENCHMARK_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

export async function runCanarySweep(limit = 3): Promise<CanaryResult> {
  const dayAgo = new Date(Date.now() - 24 * 60 * 60 * 1000);

  const candidates = await prisma.agent.findMany({
    where: {
      status: "PUBLISHED",
      evalTasks: { some: {} },
      OR: [{ evalRanAt: null }, { evalRanAt: { lt: dayAgo } }],
    },
    select: { id: true, slug: true, category: { select: { slug: true } } },
    orderBy: [{ evalRanAt: { sort: "asc", nulls: "first" } }],
    take: Math.max(0, Math.min(limit, 10)),
  });

  const quarantined: string[] = [];
  for (const candidate of candidates) {
    try {
      const result = await runAgentEvals(candidate.id, undefined, "canary");
      if (result?.regression) {
        await prisma.$transaction([
          prisma.agent.update({
            where: { id: candidate.id },
            data: { status: "QUARANTINED" },
          }),
          prisma.agentEvent.create({
            data: {
              agentId: candidate.id,
              type: "quarantined",
              metadata: {
                trigger: "canary",
                passRate: Math.round(result.passRate * 100) / 100,
                previousRate:
                  result.previousRate === null
                    ? null
                    : Math.round(result.previousRate * 100) / 100,
              },
            },
          }),
        ]);
        await audit(null, "agent.quarantined", {
          agentId: candidate.id,
          slug: candidate.slug,
          passRate: result.passRate,
          previousRate: result.previousRate,
        });
        quarantined.push(candidate.slug);
        logger.warn("canary.quarantined", {
          slug: candidate.slug,
          passRate: result.passRate,
          previousRate: result.previousRate,
        });
      }
    } catch (error) {
      logger.warn("canary.eval_failed", {
        slug: candidate.slug,
        error: error instanceof Error ? error.message : "unknown",
      });
    }
  }

  let certified = 0;
  const staleCutoff = new Date(Date.now() - BENCHMARK_MAX_AGE_MS);
  for (const candidate of candidates) {
    if (quarantined.includes(candidate.slug)) continue;
    try {
      const suite = await prisma.benchmarkSuite.findFirst({
        where: { categorySlug: candidate.category.slug },
        select: { id: true },
      });
      if (!suite) continue;
      const existing = await prisma.benchmarkResult.findUnique({
        where: { agentId_suiteId: { agentId: candidate.id, suiteId: suite.id } },
        select: { ranAt: true },
      });
      if (existing && existing.ranAt > staleCutoff) continue;
      const result = await runBenchmarkSuite(candidate.id, suite.id, "canary");
      if (result) certified += 1;
    } catch (error) {
      logger.warn("canary.benchmark_failed", {
        slug: candidate.slug,
        error: error instanceof Error ? error.message : "unknown",
      });
    }
  }

  return { swept: candidates.length, quarantined, certified };
}
