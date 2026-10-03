import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { authenticateApiKey, unauthorized } from "@/lib/api-auth";
import { runAgentEvals } from "@/lib/evals";
import { enforceKeyRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function POST(request: NextRequest, ctx: { params: Promise<{ slug: string }> }) {
  const key = await authenticateApiKey(request);
  if (!key) return unauthorized();

  const limited = enforceKeyRateLimit(request, `v1:evals:${key.id}`, 6);
  if (limited) return limited;

  const { slug } = await ctx.params;
  const agent = await prisma.agent.findUnique({
    where: { slug },
    select: { id: true, sellerId: true, status: true },
  });
  if (!agent || agent.status !== "PUBLISHED") {
    return NextResponse.json({ ok: false, error: "not_found" }, { status: 404 });
  }
  if (agent.sellerId !== key.userId) {
    return NextResponse.json(
      { ok: false, error: "forbidden", message: "Only the owning seller can run evals." },
      { status: 403 }
    );
  }

  const result = await runAgentEvals(agent.id, key.userId);
  if (!result) {
    return NextResponse.json(
      { ok: false, error: "no_eval_tasks", message: "Add eval tasks before running the harness." },
      { status: 422 }
    );
  }

  return NextResponse.json(
    {
      ok: true,
      passed: result.passed,
      total: result.total,
      passRate: Math.round(result.passRate * 100) / 100,
      previousRate: result.previousRate === null ? null : Math.round(result.previousRate * 100) / 100,
      regression: result.regression,
      durationMs: result.durationMs,
      results: result.results,
    },
    { headers: { "cache-control": "no-store" } }
  );
}
