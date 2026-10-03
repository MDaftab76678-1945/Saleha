import { NextResponse, type NextRequest } from "next/server";
import { enforceRateLimit } from "@/lib/rate-limit";
import { listBenchmarks } from "@/lib/benchmarks";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const limited = enforceRateLimit(request, "public:benchmarks", 60);
  if (limited) return limited;

  const data = await listBenchmarks();
  return NextResponse.json(
    { ok: true, data },
    { headers: { "cache-control": "public, max-age=60" } }
  );
}
