import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { enforceRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(
  _request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const limited = enforceRateLimit(_request, "public:agent-detail", 90);
  if (limited) return limited;

  const { slug } = await ctx.params;

  const agent = await prisma.agent.findUnique({
    where: { slug },
    include: {
      seller: {
        select: { id: true, name: true, bio: true, website: true, createdAt: true },
      },
      category: { select: { name: true, slug: true } },
      versions: {
        orderBy: { createdAt: "desc" },
        take: 10,
        select: { version: true, changelog: true, createdAt: true },
      },
      riskAssessments: { orderBy: { createdAt: "desc" }, take: 1 },
      benchmarkResults: {
        orderBy: { ranAt: "desc" },
        select: {
          passed: true,
          total: true,
          passRate: true,
          trigger: true,
          ranAt: true,
          suite: { select: { slug: true, name: true } },
        },
      },
      reviews: {
        where: { status: "PUBLISHED" },
        orderBy: { createdAt: "desc" },
        take: 10,
        select: { rating: true, title: true, body: true, createdAt: true },
      },
    },
  });

  if (!agent || agent.status !== "PUBLISHED") {
    return NextResponse.json({ ok: false, error: "not_found" }, { status: 404 });
  }

  const assessment = agent.riskAssessments[0];

  return NextResponse.json({
    ok: true,
    data: {
      id: agent.id,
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
      homepageUrl: agent.homepageUrl,
      downloads: agent.downloads,
      viewCount: agent.viewCount,
      ratingAverage: agent.ratingAverage,
      ratingCount: agent.ratingCount,
      featured: agent.featured,
      verified: agent.verified,
      riskLevel: agent.riskLevel,
      riskScore: agent.riskScore,
      riskAssessment: assessment
        ? {
            level: assessment.level,
            score: assessment.score,
            findings: assessment.findings,
            assessedAt: assessment.createdAt,
          }
        : null,
      tags: agent.tags,
      manifest: agent.manifest,
      demo: agent.demo,
      category: agent.category,
      seller: agent.seller,
      certifications: agent.benchmarkResults.map((result) => ({
        suite: { slug: result.suite.slug, name: result.suite.name },
        passed: result.passed,
        total: result.total,
        passRate: result.passRate,
        trigger: result.trigger,
        ranAt: result.ranAt,
      })),
      versions: agent.versions,
      reviews: agent.reviews,
      publishedAt: agent.createdAt,
      updatedAt: agent.updatedAt,
    },
  });
}
