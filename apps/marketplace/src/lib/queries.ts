import type { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";
import { agentCardSelect, type AgentCardData } from "@/lib/utils";
import { semanticRank } from "@/lib/search";

export const PAGE_SIZE = 24;

export type SortOption = "trending" | "newest" | "rating" | "price-asc" | "price-desc";

const orderByMap: Record<SortOption, Prisma.AgentOrderByWithRelationInput[]> = {
  trending: [{ downloads: "desc" }],
  newest: [{ createdAt: "desc" }],
  rating: [{ ratingAverage: "desc" }, { ratingCount: "desc" }],
  "price-asc": [{ pricing: "asc" }, { priceCents: "asc" }],
  "price-desc": [{ pricing: "desc" }, { priceCents: "desc" }],
};

export type SearchMode = "hybrid" | "semantic" | "keyword";

export type BrowseFilters = {
  q?: string;
  category?: string;
  pricing?: "FREE" | "FIXED" | "SUBSCRIPTION";
  sort?: SortOption;
  page?: number;
  verified?: boolean;
  skill?: string;
  risk?: "LOW" | "MEDIUM" | "HIGH";
  mode?: SearchMode;
};

function buildWhere(filters: BrowseFilters, withQuery = true): Prisma.AgentWhereInput {
  const where: Prisma.AgentWhereInput = { status: "PUBLISHED" };

  if (withQuery && filters.q) {
    const q = filters.q.trim();
    where.OR = [
      { name: { contains: q, mode: "insensitive" } },
      { tagline: { contains: q, mode: "insensitive" } },
      { description: { contains: q, mode: "insensitive" } },
      { tags: { has: q.toLowerCase() } },
      { seller: { name: { contains: q, mode: "insensitive" } } },
    ];
  }

  if (filters.category) where.category = { slug: filters.category };
  if (filters.pricing) where.pricing = filters.pricing;
  if (filters.verified) where.verified = true;
  if (filters.skill) where.skills = { some: { slug: filters.skill } };
  if (filters.risk) where.riskLevel = filters.risk;

  return where;
}

export async function browseAgents(filters: BrowseFilters, pageSize = PAGE_SIZE) {
  const page = Math.max(1, filters.page ?? 1);
  const sort: SortOption = filters.sort ?? "trending";

  if (filters.q) {
    const mode = filters.mode ?? "hybrid";
    const ranked = mode === "keyword" ? [] : await semanticRank(filters.q);
    if (mode !== "keyword" && ranked.length > 0) {
      const [keywordRows, filterMatches] = await Promise.all([
        prisma.agent.findMany({
          where: buildWhere(filters),
          select: { id: true },
          orderBy: orderByMap[sort],
        }),
        prisma.agent.findMany({
          where: buildWhere(filters, false),
          select: { id: true },
        }),
      ]);

      const filterIds = new Set(filterMatches.map((row) => row.id));
      const keywordIds = keywordRows.map((row) => row.id);

      const semanticIds = ranked
        .filter((row) => row.score >= 0.15 && filterIds.has(row.id))
        .map((row) => row.id);
      const semanticSet = new Set(semanticIds);
      const keywordOnlyIds =
        mode === "semantic" ? [] : keywordIds.filter((id) => !semanticSet.has(id));

      const merged = [...semanticIds, ...keywordOnlyIds];
      const total = merged.length;
      const pages = Math.max(1, Math.ceil(total / pageSize));
      const pageIds = merged.slice((page - 1) * pageSize, page * pageSize);

      if (pageIds.length === 0) return { agents: [] as AgentCardData[], total, page, pages };

      const rows = await prisma.agent.findMany({
        where: { id: { in: pageIds } },
        select: agentCardSelect(),
      });
      const byId = new Map(rows.map((row) => [row.id, row]));
      const scoreById = new Map(ranked.map((row) => [row.id, row.score]));
      const agents = pageIds
        .map((id) => byId.get(id))
        .filter((row): row is AgentCardData => Boolean(row))
        .map((row) =>
          scoreById.has(row.id) ? { ...row, matchScore: scoreById.get(row.id) } : row
        );

      return { agents, total, page, pages };
    }
  }

  const where = buildWhere(filters);
  const [agents, total] = await Promise.all([
    prisma.agent.findMany({
      where,
      select: agentCardSelect(),
      orderBy: orderByMap[sort],
      take: pageSize,
      skip: (page - 1) * pageSize,
    }),
    prisma.agent.count({ where }),
  ]);

  return {
    agents: agents as AgentCardData[],
    total,
    page,
    pages: Math.max(1, Math.ceil(total / pageSize)),
  };
}

export async function getAgentBySlug(slug: string) {
  return prisma.agent.findUnique({
    where: { slug },
    include: {
      category: true,
      seller: { select: { id: true, name: true, bio: true, website: true, createdAt: true } },
      versions: { orderBy: { createdAt: "desc" }, take: 5 },
      riskAssessments: { orderBy: { createdAt: "desc" }, take: 1 },
      skills: { orderBy: { installs: "desc" } },
      mcpServers: { orderBy: { installs: "desc" } },
    },
  });
}

export async function listCategories() {
  return prisma.category.findMany({
    orderBy: { name: "asc" },
    include: { _count: { select: { agents: { where: { status: "PUBLISHED" } } } } },
  });
}

export async function getFeaturedAgents(limit = 6) {
  return prisma.agent.findMany({
    where: { status: "PUBLISHED", featured: true },
    select: agentCardSelect(),
    orderBy: [{ ratingAverage: "desc" }, { downloads: "desc" }],
    take: limit,
  }) as Promise<AgentCardData[]>;
}

export async function getTrendingAgents(limit = 8) {
  return prisma.agent.findMany({
    where: { status: "PUBLISHED" },
    select: agentCardSelect(),
    orderBy: [{ downloads: "desc" }],
    take: limit,
  }) as Promise<AgentCardData[]>;
}

export async function getNewestAgents(limit = 6) {
  return prisma.agent.findMany({
    where: { status: "PUBLISHED" },
    select: agentCardSelect(),
    orderBy: [{ createdAt: "desc" }],
    take: limit,
  }) as Promise<AgentCardData[]>;
}

export async function getSeller(id: string) {
  return prisma.user.findUnique({
    where: { id },
    include: {
      agents: {
        where: { status: "PUBLISHED" },
        select: agentCardSelect(),
        orderBy: { downloads: "desc" },
      },
    },
  });
}

export async function getMarketplaceStats() {
  const [agents, sellers, reviews, downloads] = await Promise.all([
    prisma.agent.count({ where: { status: "PUBLISHED" } }),
    prisma.user.count({ where: { role: "SELLER" } }),
    prisma.review.count({ where: { status: "PUBLISHED" } }),
    prisma.agent.aggregate({ _sum: { downloads: true }, where: { status: "PUBLISHED" } }),
  ]);
  return { agents, sellers, reviews, downloads: downloads._sum.downloads ?? 0 };
}
