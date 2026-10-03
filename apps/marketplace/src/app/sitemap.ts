import type { MetadataRoute } from "next";
import { prisma } from "@/lib/db";

export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = process.env.APP_URL ?? "http://localhost:3000";

  const [agents, categories, mcpServers, skills] = await Promise.all([
    prisma.agent.findMany({
      where: { status: "PUBLISHED" },
      select: { slug: true, updatedAt: true },
    }),
    prisma.category.findMany({ select: { slug: true } }),
    prisma.mcpServer.findMany({ select: { slug: true } }),
    prisma.skill.findMany({ select: { slug: true } }),
  ]);

  const staticRoutes: MetadataRoute.Sitemap = [
    { url: base, changeFrequency: "daily", priority: 1 },
    { url: `${base}/browse`, changeFrequency: "hourly", priority: 0.9 },
    { url: `${base}/categories`, changeFrequency: "weekly", priority: 0.7 },
    { url: `${base}/skills`, changeFrequency: "weekly", priority: 0.7 },
    { url: `${base}/mcp`, changeFrequency: "weekly", priority: 0.7 },
    { url: `${base}/leaderboard`, changeFrequency: "daily", priority: 0.6 },
    { url: `${base}/pricing`, changeFrequency: "monthly", priority: 0.5 },
    { url: `${base}/docs`, changeFrequency: "monthly", priority: 0.6 },
    { url: `${base}/docs/registry-api`, changeFrequency: "monthly", priority: 0.6 },
    { url: `${base}/docs/registry-runbook`, changeFrequency: "monthly", priority: 0.6 },
    { url: `${base}/security`, changeFrequency: "monthly", priority: 0.5 },
    { url: `${base}/stack`, changeFrequency: "weekly", priority: 0.5 },
    { url: `${base}/compose`, changeFrequency: "weekly", priority: 0.5 },
    { url: `${base}/compare`, changeFrequency: "weekly", priority: 0.4 },
    { url: `${base}/register`, changeFrequency: "monthly", priority: 0.4 },
  ];

  return [
    ...staticRoutes,
    ...categories.map((category) => ({
      url: `${base}/categories/${category.slug}`,
      changeFrequency: "weekly" as const,
      priority: 0.6,
    })),
    ...skills.map((skill) => ({
      url: `${base}/skills/${skill.slug}`,
      changeFrequency: "weekly" as const,
      priority: 0.6,
    })),
    ...mcpServers.map((server) => ({
      url: `${base}/mcp/${server.slug}`,
      changeFrequency: "weekly" as const,
      priority: 0.6,
    })),
    ...agents.map((agent) => ({
      url: `${base}/agents/${agent.slug}`,
      lastModified: agent.updatedAt,
      changeFrequency: "weekly" as const,
      priority: 0.8,
    })),
  ];
}
