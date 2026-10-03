import { NextRequest } from "next/server";
import { runCanarySweep } from "@/lib/canary";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const secret =
    request.headers.get("x-cron-secret") ??
    request.nextUrl.searchParams.get("secret") ??
    "";
  const expected = process.env.CRON_SECRET ?? "saleha-dev";

  if (secret !== expected) {
    return Response.json({ ok: false, error: "unauthorized" }, { status: 401 });
  }

  const limitRaw = Number(request.nextUrl.searchParams.get("limit") ?? 3);
  const limit = Number.isFinite(limitRaw) ? Math.trunc(limitRaw) : 3;
  const result = await runCanarySweep(limit);
  return Response.json({ ok: true, ...result });
}
