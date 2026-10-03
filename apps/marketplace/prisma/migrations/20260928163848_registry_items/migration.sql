-- CreateTable
CREATE TABLE "RegistryItem" (
    "id" TEXT NOT NULL,
    "source" TEXT NOT NULL,
    "externalId" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "description" TEXT NOT NULL DEFAULT '',
    "url" TEXT,
    "tags" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "trustScore" INTEGER NOT NULL DEFAULT 0,
    "raw" JSONB,
    "embedding" vector(384),
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,

    CONSTRAINT "RegistryItem_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "RegistryItem_source_trustScore_idx" ON "RegistryItem"("source", "trustScore");

-- CreateIndex
CREATE UNIQUE INDEX "RegistryItem_source_externalId_key" ON "RegistryItem"("source", "externalId");
