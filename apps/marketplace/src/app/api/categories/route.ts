import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { enforceRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const limited = enforceRateLimit(request, "public:categories", 60);
  if (limited) return limited;

  const categories = await prisma.category.findMany({
    orderBy: { name: "asc" },
    include: { _count: { select: { agents: { where: { status: "PUBLISHED" } } } } },
  });

  return NextResponse.json({
    ok: true,
    data: categories.map((category) => ({
      slug: category.slug,
      name: category.name,
      description: category.description,
      icon: category.icon,
      agentCount: category._count.agents,
    })),
  });
}
