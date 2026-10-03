import { NextResponse } from "next/server";
import { runnerCount } from "@/lib/sandbox-exec";
import { sandboxHealth } from "@/lib/sandbox";

export const dynamic = "force-dynamic";

export async function GET() {
  const { ok, probe } = await sandboxHealth();
  return NextResponse.json(
    {
      ok,
      probe,
      image: process.env.SANDBOX_IMAGE ?? "python:3.14-slim",
      runners: runnerCount(),
    },
    { headers: { "cache-control": "no-store" } }
  );
}
