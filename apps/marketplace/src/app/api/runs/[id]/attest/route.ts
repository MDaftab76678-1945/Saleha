import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { verifyAttestation } from "@/lib/attest";

export const dynamic = "force-dynamic";

export async function GET(
  _request: NextRequest,
  ctx: { params: Promise<{ id: string }> }
) {
  const { id } = await ctx.params;
  const run = await prisma.playgroundRun.findUnique({
    where: { id },
    select: {
      attestation: true,
      sandboxMode: true,
      durationMs: true,
      output: true,
      createdAt: true,
      agent: { select: { slug: true } },
    },
  });
  if (!run) {
    return NextResponse.json({ ok: false, error: "not_found" }, { status: 404 });
  }
  if (!run.attestation || !run.output || run.sandboxMode !== "REAL") {
    return NextResponse.json({
      ok: true,
      attested: false,
      reason: "run was not executed in the real sandbox",
    });
  }

  const { ok, recomputed } = verifyAttestation(run.attestation, {
    durationMs: run.durationMs ?? 0,
    output: run.output,
    slug: run.agent.slug,
  });

  return NextResponse.json(
    {
      ok: true,
      attested: true,
      valid: ok,
      stored: run.attestation,
      recomputed,
      algorithm: "HMAC-SHA256(imageDigest|durationMs|output)",
    },
    { headers: { "cache-control": "no-store" } }
  );
}
