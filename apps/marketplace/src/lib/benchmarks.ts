import type { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";
import { executeRun, requireRealRuns } from "@/lib/runner";
import { gradeTask, type EvalTaskResult } from "@/lib/evals";

export type BenchmarkRunResult = {
  suiteId: string;
  suiteSlug: string;
  suiteName: string;
  passed: number;
  total: number;
  passRate: number;
  durationMs: number;
  results: EvalTaskResult[];
};

export async function runBenchmarkSuite(
  agentId: string,
  suiteId: string,
  trigger: string = "manual"
): Promise<BenchmarkRunResult | null> {
  const [agent, suite] = await Promise.all([
    prisma.agent.findUnique({ where: { id: agentId } }),
    prisma.benchmarkSuite.findUnique({
      where: { id: suiteId },
      include: { cases: { orderBy: { order: "asc" } } },
    }),
  ]);
  if (!agent || !suite || suite.cases.length === 0) return null;

  const started = Date.now();
  const runs = await Promise.all(
    suite.cases.map(async (testCase) => {
      const run = await executeRun(
        {
          slug: agent.slug,
          name: agent.name,
          version: agent.version,
          tagline: agent.tagline,
          installCommand: agent.installCommand,
          demo: agent.demo,
        },
        testCase.input
      );
      return { testCase, ...run };
    })
  );
  requireRealRuns(runs);
  const results: EvalTaskResult[] = await Promise.all(
    runs.map(async ({ testCase, output }) => {
      const judged = await gradeTask(output, testCase);
      return { name: testCase.name, passed: judged.passed, by: judged.by };
    })
  );

  const durationMs = Date.now() - started;
  const passed = results.filter((result) => result.passed).length;
  const total = results.length;
  const passRate = passed / total;
  const data = {
    passed,
    total,
    passRate,
    durationMs,
    results: results as unknown as Prisma.InputJsonValue,
    trigger,
    ranAt: new Date(),
  };

  await prisma.benchmarkResult.upsert({
    where: { agentId_suiteId: { agentId, suiteId } },
    update: data,
    create: { ...data, agentId, suiteId },
  });

  return {
    suiteId,
    suiteSlug: suite.slug,
    suiteName: suite.name,
    passed,
    total,
    passRate,
    durationMs,
    results,
  };
}

export async function suitesForCategory(categorySlug: string) {
  return prisma.benchmarkSuite.findMany({
    where: { categorySlug },
    orderBy: { createdAt: "asc" },
    include: {
      cases: { orderBy: { order: "asc" }, select: { id: true, name: true } },
    },
  });
}

export async function listBenchmarks() {
  const suites = await prisma.benchmarkSuite.findMany({
    orderBy: [{ categorySlug: "asc" }, { createdAt: "asc" }],
    include: {
      _count: { select: { cases: true, results: true } },
      results: {
        orderBy: { passRate: "desc" },
        take: 3,
        select: {
          passRate: true,
          ranAt: true,
          agent: { select: { slug: true, name: true } },
        },
      },
    },
  });

  const aggregates = await prisma.benchmarkResult.groupBy({
    by: ["suiteId"],
    _avg: { passRate: true },
  });
  const averageBySuite = new Map(
    aggregates.map((row) => [row.suiteId, row._avg.passRate ?? 0])
  );

  return suites.map((suite) => ({
    slug: suite.slug,
    name: suite.name,
    categorySlug: suite.categorySlug,
    description: suite.description,
    caseCount: suite._count.cases,
    certified: suite._count.results,
    averagePassRate:
      Math.round((averageBySuite.get(suite.id) ?? 0) * 100) / 100,
    top: suite.results.map((result) => ({
      slug: result.agent.slug,
      name: result.agent.name,
      passRate: result.passRate,
      ranAt: result.ranAt,
    })),
  }));
}
