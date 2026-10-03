-- CreateEnum
CREATE TYPE "SandboxMode" AS ENUM ('SIMULATED', 'REAL');

-- AlterTable
ALTER TABLE "PlaygroundRun" ADD COLUMN     "sandboxMode" "SandboxMode" NOT NULL DEFAULT 'SIMULATED';
