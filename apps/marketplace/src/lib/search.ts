import { prisma } from "@/lib/db";
import { embedText } from "@/lib/embeddings";

export type RankedAgent = { id: string; score: number };

export async function semanticRank(query: string, take = 60): Promise<RankedAgent[]> {
  const trimmed = query.trim();
  if (trimmed.length < 2) return [];

  const literal = await embedText(trimmed);
  try {
    const rows = await prisma.$queryRaw<Array<{ id: string; score: number }>>`
      SELECT id, 1 - ("searchEmbedding" <=> ${literal}::vector) AS score
      FROM "Agent"
      WHERE status = 'PUBLISHED' AND "searchEmbedding" IS NOT NULL
      ORDER BY "searchEmbedding" <=> ${literal}::vector
      LIMIT ${take}
    `;
    return rows
      .map((row) => ({ id: row.id, score: Number(row.score) }))
      .filter((row) => Number.isFinite(row.score));
  } catch {
    return [];
  }
}
