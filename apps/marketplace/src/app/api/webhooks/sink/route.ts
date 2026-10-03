import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

type SunkPayload = {
  event: string | null;
  signature: string | null;
  body: string;
  receivedAt: string;
};

const store = globalThis as unknown as { __salehaWebhookSink?: SunkPayload };

export async function POST(request: NextRequest) {
  store.__salehaWebhookSink = {
    event: request.headers.get("saleha-event"),
    signature: request.headers.get("saleha-signature"),
    body: await request.text(),
    receivedAt: new Date().toISOString(),
  };
  return Response.json({ ok: true });
}

export async function GET() {
  return Response.json(store.__salehaWebhookSink ?? null, {
    headers: { "cache-control": "no-store" },
  });
}
