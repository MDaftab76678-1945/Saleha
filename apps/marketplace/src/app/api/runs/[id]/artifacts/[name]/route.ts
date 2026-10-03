import { NextResponse, type NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { getSession } from "@/lib/auth";

export const dynamic = "force-dynamic";

export async function GET(
  _request: NextRequest,
  ctx: { params: Promise<{ id: string; name: string }> }
) {
  const { id, name } = await ctx.params;
  const session = await getSession();
  if (!session) {
    return NextResponse.json({ ok: false, error: "Sign in to download." }, { status: 401 });
  }

  const run = await prisma.playgroundRun.findUnique({
    where: { id },
    select: { userId: true },
  });
  if (!run || run.userId !== session.sub) {
    return NextResponse.json({ ok: false, error: "Not found." }, { status: 404 });
  }

  const artifact = await prisma.runArtifact.findFirst({
    where: { runId: id, name },
    select: { content: true },
  });
  if (!artifact) {
    return NextResponse.json({ ok: false, error: "Artifact not found." }, { status: 404 });
  }

  return new NextResponse(artifact.content, {
    headers: {
      "content-type": "text/plain; charset=utf-8",
      "content-disposition": `attachment; filename="${name.replace(/[^\w.\-]/g, "_")}"`,
      "cache-control": "no-store",
    },
  });
}
