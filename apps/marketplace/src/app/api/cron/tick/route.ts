import { NextRequest } from "next/server";
import { runDueScheduledJobs } from "@/lib/scheduler";
import { deliverPendingWebhooks } from "@/lib/webhooks";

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

  const ran = await runDueScheduledJobs();
  const delivered = await deliverPendingWebhooks();
  return Response.json({ ok: true, ran, delivered });
}
