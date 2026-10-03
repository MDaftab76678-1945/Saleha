"use server";

import { createHash, randomBytes } from "node:crypto";
import { revalidatePath } from "next/cache";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";

export type ApiKeyState = { secret?: string; error?: string };

export async function createApiKeyAction(
  _prev: ApiKeyState,
  formData: FormData
): Promise<ApiKeyState> {
  const user = await requireUser("/dashboard/api-keys");
  const name = String(formData.get("name") ?? "").trim() || "Untitled key";

  const rateRaw = Math.floor(Number(formData.get("rateLimit") ?? 60));
  const rateLimitPerMin =
    Number.isFinite(rateRaw) && rateRaw >= 1 && rateRaw <= 10_000 ? rateRaw : 60;

  const capRaw = Number(formData.get("dailyCap") ?? 0);
  const dailySpendCapCents =
    Number.isFinite(capRaw) && capRaw > 0 ? Math.round(capRaw * 100) : null;

  const secret = `sk_saleha_${randomBytes(24).toString("hex")}`;
  const keyHash = createHash("sha256").update(secret).digest("hex");
  const keyPrefix = secret.slice(0, 18);

  await prisma.apiKey.create({
    data: { name, keyPrefix, keyHash, userId: user.sub, rateLimitPerMin, dailySpendCapCents },
  });

  revalidatePath("/dashboard/api-keys");
  return { secret };
}

export async function revokeApiKeyAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/api-keys");
  const id = String(formData.get("id") ?? "");

  await prisma.apiKey.deleteMany({ where: { id, userId: user.sub } });

  revalidatePath("/dashboard/api-keys");
}
