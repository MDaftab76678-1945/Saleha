"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { audit } from "@/lib/audit";
import { requireAdmin } from "@/lib/auth";
import { prisma } from "@/lib/db";
import {
  importRegistryItems,
  ingestPulseMcp,
  ingestX402,
  type RegistryItemInput,
} from "@/lib/federated";

const allowedSources = new Set(["import", "pulsemcp", "x402"]);

export async function refreshRegistryFeedsAction(): Promise<void> {
  const admin = await requireAdmin();

  const [pulsemcp, x402] = await Promise.all([ingestPulseMcp(), ingestX402()]);
  await audit(admin.sub, "registry.refresh", {
    pulsemcp: { ok: pulsemcp.ok, imported: pulsemcp.imported, reason: pulsemcp.reason ?? pulsemcp.error },
    x402: { ok: x402.ok, imported: x402.imported, reason: x402.reason ?? x402.error },
  });

  revalidatePath("/admin/fedex");
  const synced = pulsemcp.imported + x402.imported;
  const errors = [pulsemcp, x402]
    .filter((result) => !result.ok && result.reason !== "not_configured")
    .map((result) => result.reason ?? result.error ?? "feed failed")
    .join("; ")
    .slice(0, 300);
  redirect(`/admin/fedex?synced=${synced}${errors ? `&error=${encodeURIComponent(errors)}` : ""}`);
}

export async function importRegistryItemsAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();

  const rawSource = String(formData.get("source") ?? "import");
  const source = allowedSources.has(rawSource) ? rawSource : "import";
  const raw = String(formData.get("items") ?? "").trim();

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    redirect("/admin/fedex?error=invalid_json");
  }
  const list = Array.isArray(parsed)
    ? parsed
    : parsed && typeof parsed === "object" && Array.isArray((parsed as { items?: unknown }).items)
      ? (parsed as { items: unknown[] }).items
      : null;
  if (!list) redirect("/admin/fedex?error=invalid_json");

  const result = await importRegistryItems(source, list as RegistryItemInput[]);
  await audit(admin.sub, "registry.import", {
    source,
    imported: result.imported,
    skipped: result.skipped,
  });

  revalidatePath("/admin/fedex");
  redirect(`/admin/fedex?imported=${result.imported}&skipped=${result.skipped}`);
}

export async function deleteRegistryItemAction(formData: FormData): Promise<void> {
  const admin = await requireAdmin();
  const id = String(formData.get("id") ?? "");
  if (id) {
    await prisma.registryItem.deleteMany({ where: { id } });
    await audit(admin.sub, "registry.delete", { id });
  }

  revalidatePath("/admin/fedex");
  redirect("/admin/fedex?deleted=1");
}
