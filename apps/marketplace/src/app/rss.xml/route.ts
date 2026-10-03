import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export async function GET() {
  const base = process.env.APP_URL ?? "http://localhost:3000";
  const agents = await prisma.agent.findMany({
    where: { status: "PUBLISHED" },
    orderBy: [{ createdAt: "desc" }],
    take: 20,
    select: { slug: true, name: true, tagline: true, createdAt: true },
  });

  const items = agents
    .map(
      (agent) => `    <item>
      <title>${escapeXml(agent.name)}</title>
      <link>${base}/agents/${agent.slug}</link>
      <guid isPermaLink="true">${base}/agents/${agent.slug}</guid>
      <description>${escapeXml(agent.tagline)}</description>
      <pubDate>${agent.createdAt.toUTCString()}</pubDate>
    </item>`
    )
    .join("\n");

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Saleha — new agents</title>
    <link>${base}</link>
    <description>The latest published autonomous agents on Saleha.</description>
    <language>en</language>
    <lastBuildDate>${new Date().toUTCString()}</lastBuildDate>
${items}
  </channel>
</rss>`;

  return new Response(xml, {
    headers: {
      "content-type": "application/rss+xml; charset=utf-8",
      "cache-control": "public, max-age=300",
    },
  });
}
