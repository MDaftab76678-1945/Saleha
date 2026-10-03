import { NextRequest, NextResponse } from "next/server";
import { prisma } from "@/lib/db";

export async function GET(
  request: NextRequest,
  ctx: { params: Promise<{ code: string }> }
) {
  const { code } = await ctx.params;

  const link = await prisma.affiliateLink.findUnique({
    where: { code },
    include: { agent: { select: { slug: true, status: true } } },
  });

  if (!link || link.agent.status !== "PUBLISHED") {
    return NextResponse.redirect(new URL("/browse", request.url), 307);
  }

  await prisma.affiliateLink.update({
    where: { id: link.id },
    data: { clicks: { increment: 1 } },
  });

  const response = NextResponse.redirect(
    new URL(`/agents/${link.agent.slug}?ref=${link.code}`, request.url),
    307
  );
  response.cookies.set("saleha_ref", link.code, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
  return response;
}
