import { Prisma } from "@prisma/client";
import { prisma } from "@/lib/db";
import { embedText } from "@/lib/embeddings";
import { trustLabel, trustScore } from "@/lib/trust";

export type RegistrySource = "import" | "pulsemcp" | "x402";

export type RegistryItemInput = {
  externalId?: string;
  name?: string;
  description?: string;
  url?: string | null;
  tags?: string[];
  popularity?: number;
  raw?: unknown;
};

export type RegistryHit = {
  id: string;
  source: string;
  externalId: string;
  name: string;
  description: string;
  url: string | null;
  tags: string[];
  trustScore: number;
  similarity: number;
  score: number;
  trust: { label: string; classes: string };
};

export type ImportResult = { ok: boolean; imported: number; skipped: number; error?: string };

const MAX_IMPORT = 500;
const FEED_TIMEOUT_MS = 20_000;

/**
 * Our trust score for an external registry entry: the same formula as agents
 * (unknown risk, no ratings, popularity as installs, never verified) plus
 * small boosts for a resolvable URL and a substantive description.
 */
export function registryTrust(item: {
  url?: string | null;
  description?: string;
  popularity?: number;
}): number {
  let score = trustScore({
    riskScore: null,
    ratingAverage: 0,
    ratingCount: 0,
    downloads: item.popularity ?? 0,
    verified: false,
    evalPassRate: null,
  });
  if (item.url) score += 10;
  if ((item.description ?? "").length > 120) score += 5;
  return Math.min(100, score);
}

function cleanText(value: unknown, max: number): string {
  return String(value ?? "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, max);
}

function asJson(value: unknown): Prisma.InputJsonValue | undefined {
  if (value === undefined || value === null) return undefined;
  try {
    return JSON.parse(JSON.stringify(value)) as Prisma.InputJsonValue;
  } catch {
    return undefined;
  }
}

/** Upserts items under (source, externalId) and (re)embeds each row. */
export async function importRegistryItems(
  source: string,
  items: RegistryItemInput[]
): Promise<ImportResult> {
  if (!Array.isArray(items) || items.length === 0) {
    return { ok: true, imported: 0, skipped: 0 };
  }

  let imported = 0;
  let skipped = 0;

  for (const item of items.slice(0, MAX_IMPORT)) {
    const externalId = cleanText(item?.externalId, 300);
    const name = cleanText(item?.name, 200);
    if (!externalId || !name) {
      skipped += 1;
      continue;
    }

    const description = cleanText(item?.description, 4000);
    const url = item?.url ? cleanText(item.url, 500) || null : null;
    const tags = Array.isArray(item?.tags)
      ? item.tags.map((tag) => cleanText(tag, 40).toLowerCase()).filter(Boolean).slice(0, 12)
      : [];
    const trust = registryTrust({ url, description, popularity: item?.popularity });
    const raw = asJson(item?.raw);

    try {
      const row = await prisma.registryItem.upsert({
        where: { source_externalId: { source, externalId } },
        create: { source, externalId, name, description, url, tags, trustScore: trust, raw },
        update: { name, description, url, tags, trustScore: trust, raw },
      });
      const literal = await embedText(`${name} ${description}`.trim() || name);
      await prisma.$executeRaw`
        UPDATE "RegistryItem" SET embedding = ${literal}::vector WHERE id = ${row.id}
      `;
      imported += 1;
    } catch {
      skipped += 1;
    }
  }

  return { ok: true, imported, skipped };
}

type FeedResult = ImportResult & { reason?: string };

function notConfigured(): FeedResult {
  return { ok: false, reason: "not_configured", imported: 0, skipped: 0 };
}

function feedError(error: unknown): FeedResult {
  const message = error instanceof Error ? error.message : String(error);
  return { ok: false, error: message.slice(0, 300), imported: 0, skipped: 0 };
}

/**
 * PulseMCP server feed — requires PULSEMCP_API_KEY (optional
 * PULSEMCP_TENANT_ID). Without the key the ingest is disabled, not broken.
 */
export async function ingestPulseMcp(): Promise<FeedResult> {
  const apiKey = process.env.PULSEMCP_API_KEY;
  if (!apiKey) return notConfigured();

  try {
    const headers: Record<string, string> = { accept: "application/json", "x-api-key": apiKey };
    const tenantId = process.env.PULSEMCP_TENANT_ID;
    if (tenantId) headers["x-tenant-id"] = tenantId;

    const items: RegistryItemInput[] = [];
    let cursor: string | null = null;

    for (let page = 0; page < 5 && items.length < MAX_IMPORT; page++) {
      const url = new URL("https://api.pulsemcp.com/v0.1/servers");
      url.searchParams.set("limit", "100");
      if (cursor) url.searchParams.set("cursor", cursor);

      const response = await fetch(url, {
        headers,
        signal: AbortSignal.timeout(FEED_TIMEOUT_MS),
      });
      if (!response.ok) throw new Error(`pulsemcp status ${response.status}`);
      const json = (await response.json()) as Record<string, unknown>;

      const rows = Array.isArray(json.servers)
        ? (json.servers as unknown[])
        : Array.isArray(json.items)
          ? (json.items as unknown[])
          : [];
      for (const entry of rows) {
        const wrapper = (entry ?? {}) as Record<string, unknown>;
        const server = (wrapper.server ?? wrapper) as Record<string, unknown>;
        const externalId = cleanText(server.id ?? server.slug ?? server.name, 300);
        if (!externalId) continue;
        items.push({
          externalId: `srv:${externalId}`,
          name: cleanText(server.title ?? server.name ?? externalId, 200),
          description: cleanText(server.description, 4000),
          url:
            cleanText(server.websiteUrl ?? server.url ?? server.homepage, 500) ||
            null,
          tags: Array.isArray(server.tags)
            ? (server.tags as unknown[]).map((tag) => cleanText(tag, 40).toLowerCase()).filter(Boolean)
            : [],
          popularity:
            Number(server.downloads ?? server.installs ?? wrapper.popularity ?? 0) || 0,
          raw: entry,
        });
      }

      const next = cleanText(json.nextCursor ?? json.cursor, 200);
      if (!next || next === cursor) break;
      cursor = next;
    }

    return await importRegistryItems("pulsemcp", items);
  } catch (error) {
    return feedError(error);
  }
}

const DEFAULT_X402_REGISTRY = "https://facilitator.payai.network/discovery/resources";

/**
 * x402 Bazaar discovery feed — X402_REGISTRY_URL (defaults to the public
 * PayAI discovery endpoint; no key required).
 */
export async function ingestX402(): Promise<FeedResult> {
  const endpoint = process.env.X402_REGISTRY_URL?.trim() || DEFAULT_X402_REGISTRY;

  try {
    const response = await fetch(endpoint, {
      headers: { accept: "application/json" },
      signal: AbortSignal.timeout(FEED_TIMEOUT_MS),
    });
    if (!response.ok) throw new Error(`x402 registry status ${response.status}`);
    const json = (await response.json()) as unknown;

    const rows = Array.isArray(json)
      ? json
      : Array.isArray((json as Record<string, unknown>)?.items)
        ? ((json as Record<string, unknown>).items as unknown[])
        : Array.isArray((json as Record<string, unknown>)?.resources)
          ? ((json as Record<string, unknown>).resources as unknown[])
          : [];

    const items: RegistryItemInput[] = [];
    for (const entry of rows.slice(0, MAX_IMPORT)) {
      const row = (entry ?? {}) as Record<string, unknown>;
      const resource =
        typeof entry === "string"
          ? cleanText(entry, 500)
          : cleanText(row.resource ?? row.url, 500);
      if (!resource) continue;
      const extensions = row.extensions as
        | { bazaar?: { info?: unknown } }
        | undefined;
      const info = (extensions?.bazaar?.info ?? row.metadata ?? {}) as Record<
        string,
        unknown
      >;
      const type = cleanText(row.type ?? info.type, 40);
      const tool = cleanText(row.tool ?? row.name, 120);
      const host = resource.replace(/^https?:\/\//, "").split("/")[0];
      const description = cleanText(info.description ?? info.about, 4000);

      items.push({
        externalId: `${resource}${tool ? `::${tool}` : ""}`,
        name: cleanText(info.name ?? info.title ?? host, 200) || "x402 resource",
        description: description || `x402 ${type || "paid"} resource endpoint`,
        url: resource,
        tags: ["x402", ...(type ? [type.toLowerCase()] : [])],
        popularity: Number(info.popularity ?? 0) || 0,
        raw: entry,
      });
    }

    return await importRegistryItems("x402", items);
  } catch (error) {
    return feedError(error);
  }
}

const KEYWORD_SCORE = 0.55;
const SEMANTIC_WEIGHT = 0.75;
const TRUST_WEIGHT = 0.25;

/**
 * Hybrid search over registry items: cosine similarity over pgvector (when
 * embeddings exist) union keyword matches, ranked with a trust-score overlay.
 * Empty query returns the most-trusted entries (browse mode).
 */
export async function searchFederated(query: string, limit = 20): Promise<RegistryHit[]> {
  const trimmed = query.trim();
  const select = {
    id: true,
    source: true,
    externalId: true,
    name: true,
    description: true,
    url: true,
    tags: true,
    trustScore: true,
  } as const;

  if (!trimmed) {
    const rows = await prisma.registryItem.findMany({
      orderBy: [{ trustScore: "desc" }, { createdAt: "desc" }],
      take: limit,
      select,
    });
    return rows.map((row) => ({
      ...row,
      similarity: 0,
      score: row.trustScore / 100,
      trust: trustLabel(row.trustScore),
    }));
  }

  let semantic: Array<{ id: string; similarity: number }> = [];
  try {
    const literal = await embedText(trimmed.slice(0, 2000));
    const rows = await prisma.$queryRaw<Array<{ id: string; similarity: unknown }>>`
      SELECT id, 1 - (embedding <=> ${literal}::vector) AS similarity
      FROM "RegistryItem"
      WHERE embedding IS NOT NULL
      ORDER BY embedding <=> ${literal}::vector
      LIMIT 40
    `;
    semantic = rows
      .map((row) => ({ id: row.id, similarity: Number(row.similarity) }))
      .filter((row) => Number.isFinite(row.similarity) && row.similarity > 0.05);
  } catch {
    semantic = [];
  }

  const keyword = await prisma.registryItem.findMany({
    where: {
      OR: [
        { name: { contains: trimmed, mode: "insensitive" } },
        { description: { contains: trimmed, mode: "insensitive" } },
        { tags: { has: trimmed.toLowerCase() } },
      ],
    },
    take: 40,
    select,
  });

  const ids = new Set<string>([
    ...semantic.map((row) => row.id),
    ...keyword.map((row) => row.id),
  ]);
  if (ids.size === 0) return [];

  const rows = await prisma.registryItem.findMany({
    where: { id: { in: [...ids] } },
    select,
  });

  const similarityById = new Map(semantic.map((row) => [row.id, row.similarity]));
  const keywordIds = new Set(keyword.map((row) => row.id));

  const hits: RegistryHit[] = rows.map((row) => {
    const semanticScore = similarityById.get(row.id) ?? 0;
    const sim = Math.max(semanticScore, keywordIds.has(row.id) ? KEYWORD_SCORE : 0);
    const score =
      SEMANTIC_WEIGHT * sim + TRUST_WEIGHT * (row.trustScore / 100);
    return {
      ...row,
      similarity: semanticScore,
      score,
      trust: trustLabel(row.trustScore),
    };
  });

  hits.sort((a, b) => b.score - a.score);
  return hits.slice(0, limit);
}
