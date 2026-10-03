import { NextResponse, type NextRequest } from "next/server";
import { browseAgents } from "@/lib/queries";
import { enforceRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const limited = enforceRateLimit(request, "public:agents", 60);
  if (limited) return limited;

  const { searchParams } = request.nextUrl;

  const q = searchParams.get("q")?.trim();
  const category = searchParams.get("category")?.trim();
  const pricing = searchParams.get("pricing")?.trim();
  const page = Math.max(1, Number(searchParams.get("page") ?? 1) || 1);
  const limit = Math.min(50, Math.max(1, Number(searchParams.get("limit") ?? 20) || 20));

  const { agents, total, pages } = await browseAgents(
    {
      q: q || undefined,
      category: category || undefined,
      pricing:
        pricing && ["FREE", "FIXED", "SUBSCRIPTION"].includes(pricing)
          ? (pricing as "FREE" | "FIXED" | "SUBSCRIPTION")
          : undefined,
      verified: searchParams.get("verified") === "true",
      sort: "trending",
      page,
    },
    limit
  );

  return NextResponse.json({
    ok: true,
    data: {
      agents,
      pagination: { page, limit, total, pages },
      mode: q ? "semantic+keyword" : "browse",
    },
  });
}
