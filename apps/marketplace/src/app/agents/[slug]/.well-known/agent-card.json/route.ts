import type { NextRequest } from "next/server";
import { agentCardResponse } from "@/lib/a2a";

export const dynamic = "force-dynamic";

export async function GET(
  request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const { slug } = await ctx.params;
  return agentCardResponse(slug, request.nextUrl.origin);
}
