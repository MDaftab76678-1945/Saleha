-- AlterTable
ALTER TABLE "EvalTask" ADD COLUMN     "vertical" TEXT NOT NULL DEFAULT 'general';

-- CreateTable
CREATE TABLE "BenchmarkSuite" (
    "id" TEXT NOT NULL,
    "slug" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "categorySlug" TEXT NOT NULL,
    "description" TEXT NOT NULL DEFAULT '',
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "BenchmarkSuite_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "BenchmarkCase" (
    "id" TEXT NOT NULL,
    "name" TEXT NOT NULL,
    "input" TEXT NOT NULL,
    "kind" TEXT NOT NULL DEFAULT 'pattern',
    "expectPattern" TEXT NOT NULL DEFAULT '',
    "rubric" TEXT,
    "order" INTEGER NOT NULL DEFAULT 0,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "suiteId" TEXT NOT NULL,

    CONSTRAINT "BenchmarkCase_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "BenchmarkResult" (
    "id" TEXT NOT NULL,
    "passed" INTEGER NOT NULL,
    "total" INTEGER NOT NULL,
    "passRate" DOUBLE PRECISION NOT NULL,
    "durationMs" INTEGER NOT NULL DEFAULT 0,
    "results" JSONB NOT NULL DEFAULT '[]',
    "trigger" TEXT NOT NULL DEFAULT 'manual',
    "ranAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "agentId" TEXT NOT NULL,
    "suiteId" TEXT NOT NULL,

    CONSTRAINT "BenchmarkResult_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "BenchmarkSuite_slug_key" ON "BenchmarkSuite"("slug");

-- CreateIndex
CREATE INDEX "BenchmarkSuite_categorySlug_idx" ON "BenchmarkSuite"("categorySlug");

-- CreateIndex
CREATE INDEX "BenchmarkCase_suiteId_order_idx" ON "BenchmarkCase"("suiteId", "order");

-- CreateIndex
CREATE INDEX "BenchmarkResult_suiteId_passRate_idx" ON "BenchmarkResult"("suiteId", "passRate");

-- CreateIndex
CREATE INDEX "BenchmarkResult_agentId_ranAt_idx" ON "BenchmarkResult"("agentId", "ranAt");

-- CreateIndex
CREATE UNIQUE INDEX "BenchmarkResult_agentId_suiteId_key" ON "BenchmarkResult"("agentId", "suiteId");

-- AddForeignKey
ALTER TABLE "BenchmarkCase" ADD CONSTRAINT "BenchmarkCase_suiteId_fkey" FOREIGN KEY ("suiteId") REFERENCES "BenchmarkSuite"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "BenchmarkResult" ADD CONSTRAINT "BenchmarkResult_agentId_fkey" FOREIGN KEY ("agentId") REFERENCES "Agent"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "BenchmarkResult" ADD CONSTRAINT "BenchmarkResult_suiteId_fkey" FOREIGN KEY ("suiteId") REFERENCES "BenchmarkSuite"("id") ON DELETE CASCADE ON UPDATE CASCADE;
