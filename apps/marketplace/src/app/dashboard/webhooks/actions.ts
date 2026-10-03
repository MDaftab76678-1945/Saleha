"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { deliverPendingWebhooks, generateWebhookSecret } from "@/lib/webhooks";

const KNOWN_EVENTS = ["run.completed", "purchase.completed"];

export async function createEndpointAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/webhooks");
  const url = String(formData.get("url") ?? "").trim().slice(0, 400);
  if (!/^https?:\/\//i.test(url)) {
    redirect("/dashboard/webhooks?error=url");
  }

  const rawEvents = String(formData.get("events") ?? "")
    .split(",")
    .map((event) => event.trim())
    .filter((event) => KNOWN_EVENTS.includes(event));
  const events = [...new Set(rawEvents)].join(",") || KNOWN_EVENTS.join(",");

  await prisma.webhookEndpoint.create({
    data: { url, events, secret: generateWebhookSecret(), userId: user.sub },
  });

  revalidatePath("/dashboard/webhooks");
  redirect("/dashboard/webhooks?created=1");
}

export async function deleteEndpointAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/webhooks");
  const id = String(formData.get("id") ?? "");
  await prisma.webhookEndpoint.deleteMany({ where: { id, userId: user.sub } });
  revalidatePath("/dashboard/webhooks");
}

export async function rotateSecretAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/webhooks");
  const id = String(formData.get("id") ?? "");
  await prisma.webhookEndpoint.updateMany({
    where: { id, userId: user.sub },
    data: { secret: generateWebhookSecret() },
  });
  revalidatePath("/dashboard/webhooks");
}

export async function toggleEndpointAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/webhooks");
  const id = String(formData.get("id") ?? "");
  const endpoint = await prisma.webhookEndpoint.findFirst({
    where: { id, userId: user.sub },
    select: { enabled: true },
  });
  if (!endpoint) return;
  await prisma.webhookEndpoint.updateMany({
    where: { id, userId: user.sub },
    data: { enabled: !endpoint.enabled },
  });
  revalidatePath("/dashboard/webhooks");
}

export async function sendTestEventAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/webhooks");
  const id = String(formData.get("id") ?? "");
  const endpoint = await prisma.webhookEndpoint.findFirst({
    where: { id, userId: user.sub },
  });
  if (!endpoint) return;

  await prisma.webhookDelivery.create({
    data: {
      event: "run.completed",
      payload: {
        test: true,
        message: "Saleha test event — verify the Saleha-Signature header.",
        agentSlug: "demo-agent",
        durationMs: 42,
        sandboxMode: "REAL",
      },
      endpointId: endpoint.id,
    },
  });
  await deliverPendingWebhooks();
  revalidatePath("/dashboard/webhooks");
}
