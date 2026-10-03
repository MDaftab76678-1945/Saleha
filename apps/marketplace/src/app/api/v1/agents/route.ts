import { NextResponse, type NextRequest } from "next/server";
import { authenticateApiKey, unauthorized } from "@/lib/api-auth";
import { browseAgents } from "@/lib/queries";
import { enforceKeyRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const key = await authenticateApiKey(request);
  if (!key) return unauthorized();

  const limited = enforceKeyRateLimit(
    request,
    `v1:agents:${key.id}`,
    Math.min(240, key.rateLimitPerMin * 4)
  );
  if (limited) return limited;

  const { searchParams } = request.nextUrl;
  const page = Math.max(1, Number(searchParams.get("page") ?? 1) || 1);
  const limit = Math.min(50, Math.max(1, Number(searchParams.get("limit") ?? 20) || 20));

  const { agents, total, pages } = await browseAgents(
    {
      category: searchParams.get("category")?.trim() || undefined,
      pricing:
        searchParams.get("pricing") && ["FREE", "FIXED", "SUBSCRIPTION"].includes(searchParams.get("pricing")!)
          ? (searchParams.get("pricing") as "FREE" | "FIXED" | "SUBSCRIPTION")
          : undefined,
      verified: searchParams.get("verified") === "true",
      sort: "trending",
      page,
    },
    limit
  );

  return NextResponse.json({
    ok: true,
    data: { agents, pagination: { page, limit, total, pages } },
  });
}
