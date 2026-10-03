"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { prisma } from "@/lib/db";
import { requireAdmin } from "@/lib/auth";

type Checkable = {
  id: string;
  slug: string;
  name: string;
  transport: string;
  endpoint: string | null;
};

async function checkServer(server: Checkable): Promise<{ status: string; latencyMs: number | null }> {
  const started = Date.now();
  const timeout = AbortSignal.timeout(5000);

  try {
    if (server.transport === "http") {
      if (!server.endpoint) return { status: "DOWN", latencyMs: null };
      const response = await fetch(server.endpoint, { method: "GET", signal: timeout, redirect: "follow" });
      return {
        status: response.ok || response.status === 401 || response.status === 405 ? "UP" : "DOWN",
        latencyMs: Date.now() - started,
      };
    }

    const pkg = server.name.toLowerCase().replace(/[^a-z0-9-]+/g, "-");
    const response = await fetch(`https://registry.npmjs.org/${pkg}`, { method: "HEAD", signal: timeout });
    return {
      status: response.ok ? "UP" : "DOWN",
      latencyMs: Date.now() - started,
    };
  } catch {
    return { status: "UNKNOWN", latencyMs: null };
  }
}

export async function runMcpHealthChecksAction(formData: FormData): Promise<void> {
  await requireAdmin();

  const selected = String(formData.get("slug") ?? "");
  const servers = await prisma.mcpServer.findMany({
    select: { id: true, slug: true, name: true, transport: true, endpoint: true },
    ...(selected ? { where: { slug: selected } } : {}),
  });

  const results = await Promise.all(servers.map(async (server) => ({ server, result: await checkServer(server) })));

  for (const { server, result } of results) {
    await prisma.mcpServer.update({
      where: { id: server.id },
      data: { status: result.status, latencyMs: result.latencyMs, lastCheckedAt: new Date() },
    });
  }

  revalidatePath("/mcp");
  redirect("/mcp?checked=1");
}
