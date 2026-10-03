import { PrismaClient } from "@prisma/client";
import { embedText } from "../src/lib/embeddings";

const prisma = new PrismaClient();

async function main() {
  const agents = await prisma.agent.findMany({
    select: {
      id: true,
      name: true,
      tagline: true,
      description: true,
      tags: true,
      manifest: true,
    },
  });

  let updated = 0;
  for (const agent of agents) {
    const manifest = (agent.manifest ?? {}) as {
      capabilities?: unknown;
      description?: unknown;
    };
    const capabilities = Array.isArray(manifest.capabilities)
      ? (manifest.capabilities as string[]).join(" ")
      : "";
    const text = [
      agent.name,
      agent.tagline,
      agent.description,
      agent.tags.join(" "),
      capabilities,
      typeof manifest.description === "string" ? manifest.description : "",
    ].join(" \n ");

    await prisma.$executeRaw`UPDATE "Agent" SET "searchEmbedding" = ${await embedText(text)}::vector WHERE id = ${agent.id}`;
    updated++;
  }

  const nulls = await prisma.$queryRaw<Array<{ count: bigint }>>`
    SELECT COUNT(*) AS count FROM "Agent" WHERE "searchEmbedding" IS NULL`;
  console.log(`Embedded ${updated} agents; nulls remaining: ${nulls[0]?.count ?? 0}`);
}

main()
  .catch((error) => {
    console.error(error);
    process.exitCode = 1;
  })
  .finally(() => prisma.$disconnect());
