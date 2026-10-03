-- AlterTable
ALTER TABLE "Agent" ADD COLUMN     "pricePerCallCents" INTEGER;

-- CreateTable
CREATE TABLE "X402Payment" (
    "id" TEXT NOT NULL,
    "network" TEXT NOT NULL,
    "scheme" TEXT NOT NULL DEFAULT 'exact',
    "payer" TEXT NOT NULL,
    "nonce" TEXT NOT NULL,
    "amount" TEXT NOT NULL,
    "amountCents" INTEGER NOT NULL,
    "asset" TEXT NOT NULL,
    "payTo" TEXT NOT NULL,
    "txHash" TEXT NOT NULL,
    "testMode" BOOLEAN NOT NULL DEFAULT false,
    "status" TEXT NOT NULL DEFAULT 'SETTLED',
    "runId" TEXT,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "agentId" TEXT NOT NULL,

    CONSTRAINT "X402Payment_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "SpendSession" (
    "id" TEXT NOT NULL,
    "budgetCents" INTEGER NOT NULL,
    "settledCents" INTEGER NOT NULL DEFAULT 0,
    "status" TEXT NOT NULL DEFAULT 'OPEN',
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "userId" TEXT NOT NULL,

    CONSTRAINT "SpendSession_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "SpendStep" (
    "id" TEXT NOT NULL,
    "index" INTEGER NOT NULL,
    "agentSlug" TEXT NOT NULL,
    "costCents" INTEGER NOT NULL,
    "status" TEXT NOT NULL DEFAULT 'SETTLED',
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "sessionId" TEXT NOT NULL,

    CONSTRAINT "SpendStep_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "X402Payment_nonce_key" ON "X402Payment"("nonce");

-- CreateIndex
CREATE INDEX "X402Payment_agentId_createdAt_idx" ON "X402Payment"("agentId", "createdAt");

-- CreateIndex
CREATE INDEX "SpendSession_userId_createdAt_idx" ON "SpendSession"("userId", "createdAt");

-- CreateIndex
CREATE INDEX "SpendStep_sessionId_idx" ON "SpendStep"("sessionId");

-- AddForeignKey
ALTER TABLE "X402Payment" ADD CONSTRAINT "X402Payment_agentId_fkey" FOREIGN KEY ("agentId") REFERENCES "Agent"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "SpendSession" ADD CONSTRAINT "SpendSession_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "SpendStep" ADD CONSTRAINT "SpendStep_sessionId_fkey" FOREIGN KEY ("sessionId") REFERENCES "SpendSession"("id") ON DELETE CASCADE ON UPDATE CASCADE;
