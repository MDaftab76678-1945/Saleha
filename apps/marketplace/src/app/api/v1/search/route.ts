import { NextResponse, type NextRequest } from "next/server";
import { authenticateApiKey, unauthorized } from "@/lib/api-auth";
import { searchFederated } from "@/lib/federated";
import { browseAgents } from "@/lib/queries";
import { enforceKeyRateLimit } from "@/lib/rate-limit";

export const dynamic = "force-dynamic";

const scopes = new Set(["marketplace", "federated", "all"]);

export async function GET(request: NextRequest) {
  const key = await authenticateApiKey(request);
  if (!key) return unauthorized();

  const limited = enforceKeyRateLimit(
    request,
    `v1:search:${key.id}`,
    Math.min(240, key.rateLimitPerMin * 4)
  );
  if (limited) return limited;

  const { searchParams } = request.nextUrl;
  const q = searchParams.get("q")?.trim();
  const category = searchParams.get("category")?.trim();
  const pricing = searchParams.get("pricing")?.trim();
  const page = Math.max(1, Number(searchParams.get("page") ?? 1) || 1);
  const limit = Math.min(50, Math.max(1, Number(searchParams.get("limit") ?? 20) || 20));
  const scopeParam = searchParams.get("scope") ?? "marketplace";
  const scope = scopes.has(scopeParam) ? scopeParam : "marketplace";

  const [market, items] = await Promise.all([
    scope === "federated"
      ? Promise.resolve({ agents: [] as Awaited<ReturnType<typeof browseAgents>>["agents"], total: 0, pages: 1 })
      : browseAgents(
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
        ),
    scope === "marketplace" || !q ? Promise.resolve([]) : searchFederated(q, limit),
  ]);

  return NextResponse.json({
    ok: true,
    data: {
      agents: market.agents,
      items,
      pagination: { page, limit, total: market.total, pages: market.pages },
      mode: scope === "federated" ? "federated" : q ? "semantic+keyword" : "browse",
      scope,
    },
  });
}
