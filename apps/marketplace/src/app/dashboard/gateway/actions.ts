"use server";

import { randomBytes } from "node:crypto";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";

export async function createChannelAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/gateway");
  const name = String(formData.get("name") ?? "").trim().slice(0, 60);
  const platform = String(formData.get("platform") ?? "webhook").trim().slice(0, 30);

  if (!name) redirect("/dashboard/gateway?error=empty");

  await prisma.gatewayChannel.create({
    data: {
      name,
      platform: platform || "webhook",
      token: randomBytes(18).toString("base64url"),
      userId: user.sub,
    },
  });

  revalidatePath("/dashboard/gateway");
  redirect("/dashboard/gateway?created=1");
}

export async function deleteChannelAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/gateway");
  const channelId = String(formData.get("channelId") ?? "");
  const channel = await prisma.gatewayChannel.findUnique({
    where: { id: channelId },
    select: { id: true, userId: true },
  });
  if (!channel || channel.userId !== user.sub) return;

  await prisma.gatewayChannel.delete({ where: { id: channel.id } });
  revalidatePath("/dashboard/gateway");
}
