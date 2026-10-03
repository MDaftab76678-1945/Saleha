import { NextResponse, type NextRequest } from "next/server";
import { authenticateApiKey, chargeApiKey, unauthorized } from "@/lib/api-auth";
import { prisma } from "@/lib/db";
import { enforceKeyRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(
  request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const key = await authenticateApiKey(request);
  if (!key) return unauthorized();

  const limited = enforceKeyRateLimit(
    request,
    `v1:agent:${key.id}`,
    Math.min(240, key.rateLimitPerMin * 4)
  );
  if (limited) return limited;

  const { slug } = await ctx.params;

  const agent = await prisma.agent.findUnique({
    where: { slug },
    include: {
      seller: { select: { id: true, name: true, bio: true, website: true } },
      category: { select: { name: true, slug: true } },
      riskAssessments: { orderBy: { createdAt: "desc" }, take: 1 },
      versions: { orderBy: { createdAt: "desc" }, take: 5 },
    },
  });

  if (!agent || agent.status !== "PUBLISHED") {
    return NextResponse.json({ ok: false, error: "not_found" }, { status: 404 });
  }

  const amountCents =
    agent.pricing === "SUBSCRIPTION"
      ? Math.max(1, Math.round((agent.priceCents ?? 0) * 0.01))
      : 0;
  const charge = amountCents > 0 ? await chargeApiKey(key, amountCents) : null;

  await prisma.usageRecord.create({
    data: {
      quantity: 1,
      amountCents: charge ? charge.chargedCents : amountCents,
      agentId: agent.id,
      userId: key.userId,
    },
  });

  const assessment = agent.riskAssessments[0];

  return NextResponse.json({
    ok: true,
    data: {
      slug: agent.slug,
      name: agent.name,
      tagline: agent.tagline,
      description: agent.description,
      version: agent.version,
      pricing: agent.pricing,
      priceCents: agent.priceCents,
      currency: agent.currency,
      installCommand: agent.installCommand,
      repoUrl: agent.repoUrl,
      downloads: agent.downloads,
      ratingAverage: agent.ratingAverage,
      ratingCount: agent.ratingCount,
      verified: agent.verified,
      featured: agent.featured,
      riskLevel: agent.riskLevel,
      riskScore: agent.riskScore,
      riskAssessment: assessment
        ? { level: assessment.level, score: assessment.score, findings: assessment.findings }
        : null,
      tags: agent.tags,
      manifest: agent.manifest,
      category: agent.category,
      seller: agent.seller,
      usage: { metered: amountCents > 0, amountCents },
    },
  });
}
