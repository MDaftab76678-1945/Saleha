import { prisma } from "@/lib/db";

export const DUPLICATE_THRESHOLD = 0.85;

export type DuplicatePair = {
  aId: string;
  aSlug: string;
  aName: string;
  bId: string;
  bSlug: string;
  bName: string;
  similarity: number;
};

type RawPair = {
  aId: string;
  aSlug: string;
  aName: string;
  bId: string;
  bSlug: string;
  bName: string;
  similarity: number;
};

export async function findDuplicateAgents(
  threshold: number = DUPLICATE_THRESHOLD
): Promise<DuplicatePair[]> {
  try {
    const rows = await prisma.$queryRaw<RawPair[]>`
      SELECT
        a."id" AS "aId",
        a."slug" AS "aSlug",
        a."name" AS "aName",
        b."id" AS "bId",
        b."slug" AS "bSlug",
        b."name" AS "bName",
        1 - (a."searchEmbedding" <=> b."searchEmbedding") AS similarity
      FROM "Agent" a
      JOIN "Agent" b ON a."id" < b."id"
      WHERE a."status" = 'PUBLISHED'
        AND b."status" = 'PUBLISHED'
        AND a."searchEmbedding" IS NOT NULL
        AND b."searchEmbedding" IS NOT NULL
        AND 1 - (a."searchEmbedding" <=> b."searchEmbedding") >= ${threshold}
      ORDER BY similarity DESC
      LIMIT 100
    `;
    return rows.map((row) => ({ ...row, similarity: Number(row.similarity) }));
  } catch {
    return [];
  }
}
