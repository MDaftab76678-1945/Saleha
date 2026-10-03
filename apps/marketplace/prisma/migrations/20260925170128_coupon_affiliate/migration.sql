-- AlterTable
ALTER TABLE "Coupon" ALTER COLUMN "agentId" DROP NOT NULL;

-- AlterTable
ALTER TABLE "Purchase" ADD COLUMN     "affiliateCode" TEXT;
