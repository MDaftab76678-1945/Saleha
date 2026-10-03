"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { Prisma } from "@prisma/client";
import { parseManifest, assessRisk, type Manifest } from "@saleha/manifest";
import { prisma } from "@/lib/db";
import { requireUser } from "@/lib/auth";
import { slugify } from "@/lib/utils";
import { embedToLiteral } from "@/lib/embeddings";
import { runAgentEvals, breakdownHeuristic } from "@/lib/evals";
import { runBenchmarkSuite } from "@/lib/benchmarks";
import { isVertical } from "@/lib/rubrics";

export type AgentFormState = {
  error?: string;
  fieldErrors?: Record<string, string[]>;
};

export type ManifestAnalysis =
  | {
      ok: true;
      suggestion: {
        name: string;
        tagline: string;
        description: string;
        installCommand: string;
        version: string;
        repoUrl: string;
        tags: string;
        license: string;
      };
      risk: { level: string; score: number; notes: string[] };
    }
  | { ok: false; errors: string[] };

const agentFormSchema = z.object({
  name: z.string().trim().min(2).max(80),
  tagline: z.string().trim().min(5).max(140),
  description: z.string().trim().min(20).max(8000),
  categoryId: z.string().min(1, "Pick a category"),
  pricing: z.enum(["FREE", "FIXED", "SUBSCRIPTION"]),
  price: z.string().optional(),
  pricePer1k: z.string().optional(),
  pricePerCall: z.string().optional(),
  installCommand: z.string().trim().min(1, "Install command is required").max(300),
  repoUrl: z.string().url("Must be a valid URL").or(z.literal("")).optional(),
  tags: z.string().max(200).optional(),
  manifestRaw: z.string().max(50000).optional(),
});

function firstSentence(text: string): string {
  const clean = text.replace(/\s+/g, " ").trim();
  const match = clean.match(/^[^.!?]+[.!?]/);
  const sentence = (match ? match[0] : clean).trim();
  return sentence.length > 140 ? `${sentence.slice(0, 137)}…` : sentence;
}

function priceToCents(pricing: string, price: string | undefined): number | null {
  if (pricing === "FREE") return null;
  const value = Number.parseFloat((price ?? "").replace(/[^0-9.]/g, ""));
  if (!Number.isFinite(value) || value <= 0) return null;
  return Math.round(value * 100);
}

function tokenPriceToCents(raw: string | undefined): number {
  const value = Number.parseFloat((raw ?? "").replace(/[^0-9.]/g, ""));
  if (!Number.isFinite(value) || value <= 0) return 0;
  return Math.min(10_000, Math.round(value * 100));
}

function perCallPriceToCents(pricing: string, raw: string | undefined): number | null {
  if (pricing === "FREE") return null;
  const value = Number.parseFloat((raw ?? "").replace(/[^0-9.]/g, ""));
  if (!Number.isFinite(value) || value <= 0) return null;
  return Math.min(1_000_000, Math.round(value * 100));
}

function parseTags(raw: string | undefined): string[] {
  if (!raw) return [];
  return Array.from(
    new Set(
      raw
        .split(",")
        .map((tag) => tag.trim().toLowerCase())
        .filter(Boolean)
    )
  ).slice(0, 10);
}

async function uniqueSlug(base: string): Promise<string> {
  const root = slugify(base) || "agent";
  let candidate = root;
  let suffix = 2;
  while (await prisma.agent.findUnique({ where: { slug: candidate } })) {
    candidate = `${root}-${suffix++}`;
  }
  return candidate;
}

function embeddingLiteral(
  data: { name: string; tagline: string; description: string; tags: string[] },
  manifest: Manifest
): string {
  return embedToLiteral(
    [
      data.name,
      data.tagline,
      data.description,
      data.tags.join(" "),
      manifest.capabilities.join(" "),
      manifest.description,
    ].join(" \n ")
  );
}

async function storeEmbedding(agentId: string, literal: string): Promise<void> {
  await prisma.$executeRaw`UPDATE "Agent" SET "searchEmbedding" = ${literal}::vector WHERE id = ${agentId}`;
}

function buildFormManifest(data: z.infer<typeof agentFormSchema>): Manifest {
  return {
    name: data.name,
    version: "0.1.0",
    description: data.description.slice(0, 500),
    author: "",
    runtime: "node",
    license: "MIT",
    capabilities: parseTags(data.tags),
    tools: [],
    models: { required: [], optional: [] },
    install: { command: data.installCommand, env: [] },
  } as unknown as Manifest;
}

export async function analyzeManifestAction(
  _prev: ManifestAnalysis | undefined,
  formData: FormData
): Promise<ManifestAnalysis> {
  const raw = String(formData.get("manifestRaw") ?? "");
  const result = parseManifest(raw);
  if (!result.success) return { ok: false, errors: result.errors };

  const manifest = result.data;
  const risk = assessRisk(manifest);

  return {
    ok: true,
    suggestion: {
      name: manifest.name,
      tagline: firstSentence(manifest.description),
      description: manifest.description,
      installCommand: manifest.install.command,
      version: manifest.version,
      repoUrl: manifest.repository ?? "",
      tags: manifest.capabilities.slice(0, 8).join(", "),
      license: manifest.license,
    },
    risk: { level: risk.level, score: risk.score, notes: risk.findings.notes },
  };
}

function readForm(formData: FormData) {
  return agentFormSchema.safeParse({
    name: formData.get("name"),
    tagline: formData.get("tagline"),
    description: formData.get("description"),
    categoryId: formData.get("categoryId"),
    pricing: formData.get("pricing") || "FREE",
    price: formData.get("price") || "",
    pricePer1k: formData.get("pricePer1k") || "",
    pricePerCall: formData.get("pricePerCall") || "",
    installCommand: formData.get("installCommand"),
    repoUrl: formData.get("repoUrl") || "",
    tags: formData.get("tags") || "",
    manifestRaw: formData.get("manifestRaw") || "",
  });
}

export async function createAgentAction(
  _prev: AgentFormState,
  formData: FormData
): Promise<AgentFormState> {
  const user = await requireUser("/dashboard/agents/new");
  const parsed = readForm(formData);
  if (!parsed.success) {
    return { fieldErrors: parsed.error.flatten().fieldErrors };
  }
  const data = parsed.data;

  let manifest: Manifest | null = null;
  if (data.manifestRaw?.trim()) {
    const result = parseManifest(data.manifestRaw);
    if (!result.success) {
      return { error: `Manifest invalid: ${result.errors[0]}` };
    }
    manifest = result.data;
  } else {
    manifest = buildFormManifest(data);
  }

  const priceCents = priceToCents(data.pricing, data.price);
  if (data.pricing !== "FREE" && priceCents === null) {
    return { fieldErrors: { price: ["Enter a price greater than 0"] } };
  }

  const risk = assessRisk(manifest);
  const slug = await uniqueSlug(data.name);

  const agent = await prisma.agent.create({
    data: {
      slug,
      name: data.name,
      tagline: data.tagline,
      description: data.description,
      installCommand: data.installCommand,
      repoUrl: data.repoUrl || null,
      pricing: data.pricing,
      priceCents,
      pricePer1kTokensCents: tokenPriceToCents(data.pricePer1k),
      pricePerCallCents: perCallPriceToCents(data.pricing, data.pricePerCall),
      status: "DRAFT",
      version: manifest.version,
      tags: parseTags(data.tags),
      manifest: manifest as unknown as Prisma.InputJsonValue,
      riskLevel: risk.level,
      riskScore: risk.score,
      sellerId: user.sub,
      categoryId: data.categoryId,
      versions: {
        create: {
          version: manifest.version,
          changelog: "Initial draft.",
          manifest: manifest as unknown as Prisma.InputJsonValue,
        },
      },
      riskAssessments: {
        create: {
          level: risk.level,
          score: risk.score,
          findings: {
            permissions: risk.findings.permissions,
            networkAccess: risk.findings.networkAccess,
            dataAccess: risk.findings.dataAccess,
            notes: risk.findings.notes,
          } as unknown as Prisma.InputJsonValue,
        },
      },
      events: { create: { type: "created" } },
    },
  });

  await storeEmbedding(agent.id, embeddingLiteral({ ...data, tags: parseTags(data.tags) }, manifest));

  revalidatePath("/dashboard/agents");
  redirect(`/dashboard/agents?created=${agent.slug}`);
}

export async function updateAgentAction(
  _prev: AgentFormState,
  formData: FormData
): Promise<AgentFormState> {
  const user = await requireUser("/dashboard/agents");
  const agentId = String(formData.get("agentId") ?? "");
  const existing = await prisma.agent.findUnique({ where: { id: agentId } });

  if (!existing) return { error: "Agent not found." };
  if (existing.sellerId !== user.sub && user.role !== "ADMIN") {
    return { error: "You do not own this agent." };
  }

  const parsed = readForm(formData);
  if (!parsed.success) {
    return { fieldErrors: parsed.error.flatten().fieldErrors };
  }
  const data = parsed.data;

  let manifest: Manifest;
  if (data.manifestRaw?.trim()) {
    const result = parseManifest(data.manifestRaw);
    if (!result.success) return { error: `Manifest invalid: ${result.errors[0]}` };
    manifest = result.data;
  } else {
    manifest = buildFormManifest(data);
  }

  const priceCents = priceToCents(data.pricing, data.price);
  if (data.pricing !== "FREE" && priceCents === null) {
    return { fieldErrors: { price: ["Enter a price greater than 0"] } };
  }

  const risk = assessRisk(manifest);

  await prisma.agent.update({
    where: { id: agentId },
    data: {
      name: data.name,
      tagline: data.tagline,
      description: data.description,
      installCommand: data.installCommand,
      repoUrl: data.repoUrl || null,
      pricing: data.pricing,
      priceCents,
      pricePer1kTokensCents: tokenPriceToCents(data.pricePer1k),
      pricePerCallCents: perCallPriceToCents(data.pricing, data.pricePerCall),
      tags: parseTags(data.tags),
      categoryId: data.categoryId,
      version: manifest.version,
      manifest: manifest as unknown as Prisma.InputJsonValue,
      riskLevel: risk.level,
      riskScore: risk.score,
      riskAssessments: {
        create: {
          level: risk.level,
          score: risk.score,
          findings: {
            permissions: risk.findings.permissions,
            networkAccess: risk.findings.networkAccess,
            dataAccess: risk.findings.dataAccess,
            notes: risk.findings.notes,
          } as unknown as Prisma.InputJsonValue,
        },
      },
      events: { create: { type: "updated" } },
    },
  });

  await storeEmbedding(agentId, embeddingLiteral({ ...data, tags: parseTags(data.tags) }, manifest));

  revalidatePath("/dashboard/agents");
  revalidatePath(`/agents/${existing.slug}`);
  redirect("/dashboard/agents?saved=1");
}

export async function submitForReviewAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/agents");
  const agentId = String(formData.get("agentId") ?? "");
  const agent = await prisma.agent.findUnique({ where: { id: agentId } });

  if (!agent || (agent.sellerId !== user.sub && user.role !== "ADMIN")) return;
  if (
    agent.status === "DRAFT" ||
    agent.status === "SUSPENDED" ||
    agent.status === "QUARANTINED"
  ) {
    await prisma.agent.update({
      where: { id: agentId },
      data: { status: "PENDING", events: { create: { type: "submitted" } } },
    });
  }

  revalidatePath("/dashboard/agents");
}

export async function withdrawAgentAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/agents");
  const agentId = String(formData.get("agentId") ?? "");
  const agent = await prisma.agent.findUnique({ where: { id: agentId } });

  if (!agent || (agent.sellerId !== user.sub && user.role !== "ADMIN")) return;
  if (agent.status === "PENDING") {
    await prisma.agent.update({
      where: { id: agentId },
      data: { status: "DRAFT", events: { create: { type: "withdrawn" } } },
    });
  }

  revalidatePath("/dashboard/agents");
}

export async function runEvalsAction(formData: FormData): Promise<void> {
  const user = await requireUser("/dashboard/agents");
  const agentId = String(formData.get("agentId") ?? "");
  const agent = await prisma.agent.findUnique({
    where: { id: agentId },
    select: { sellerId: true, slug: true },
  });

  if (!agent || (agent.sellerId !== user.sub && user.role !== "ADMIN")) return;
  const result = await runAgentEvals(agentId, user.sub);
  revalidatePath("/dashboard/agents");
  if (result) {
    const regression = result.regression ? "&regression=1" : "";
    redirect(
      `/dashboard/agents?evals=${encodeURIComponent(agent.slug)}&passed=${result.passed}&total=${result.total}${regression}`
    );
  }
}

async function requireAgentOwner(agentId: string) {
  const user = await requireUser("/dashboard/agents");
  const agent = await prisma.agent.findUnique({
    where: { id: agentId },
    select: { sellerId: true, slug: true },
  });
  if (!agent || (agent.sellerId !== user.sub && user.role !== "ADMIN")) return null;
  return { user, agent };
}

export async function addEvalTaskAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const owner = await requireAgentOwner(agentId);
  if (!owner) return;

  const name = String(formData.get("name") ?? "").trim().slice(0, 80);
  const input = String(formData.get("input") ?? "").trim().slice(0, 600);
  const kind = String(formData.get("kind") ?? "pattern") === "judge" ? "judge" : "pattern";
  const expectPattern = String(formData.get("expectPattern") ?? "").trim().slice(0, 300);
  const rubric = String(formData.get("rubric") ?? "").trim().slice(0, 1000);
  const verticalRaw = String(formData.get("vertical") ?? "general");
  const vertical = isVertical(verticalRaw) ? verticalRaw : "general";
  if (!name || !input) return;
  if (kind === "pattern" && !expectPattern) return;
  if (kind === "judge" && !rubric) return;

  const last = await prisma.evalTask.findFirst({
    where: { agentId },
    orderBy: { order: "desc" },
    select: { order: true },
  });

  await prisma.evalTask.create({
    data: {
      agentId,
      name,
      input,
      kind,
      expectPattern: kind === "pattern" ? expectPattern : "",
      rubric: kind === "judge" ? rubric : null,
      vertical: kind === "judge" ? vertical : "general",
      order: (last?.order ?? -1) + 1,
    },
  });

  revalidatePath(`/dashboard/agents/${agentId}/evals`);
}

export async function deleteEvalTaskAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const taskId = String(formData.get("taskId") ?? "");
  const owner = await requireAgentOwner(agentId);
  if (!owner) return;

  await prisma.evalTask.deleteMany({ where: { id: taskId, agentId } });
  revalidatePath(`/dashboard/agents/${agentId}/evals`);
}

export async function runEvalsOnPageAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const owner = await requireAgentOwner(agentId);
  if (!owner) return;

  const result = await runAgentEvals(agentId, owner.user.sub);
  const query = result
    ? `?passed=${result.passed}&total=${result.total}${result.regression ? "&regression=1" : ""}`
    : "?error=no_tasks";
  revalidatePath(`/dashboard/agents/${agentId}/evals`);
  redirect(`/dashboard/agents/${agentId}/evals${query}`);
}

export async function runCertificationAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const suiteId = String(formData.get("suiteId") ?? "");
  const owner = await requireAgentOwner(agentId);
  if (!owner) return;

  const result = await runBenchmarkSuite(agentId, suiteId, "manual");
  revalidatePath(`/dashboard/agents/${agentId}/evals`);
  redirect(
    result
      ? `/dashboard/agents/${agentId}/evals?cert=${result.passed}&certTotal=${result.total}`
      : `/dashboard/agents/${agentId}/evals?error=no_suite`
  );
}

/** Judge playground (Jev/Laya pattern): grade a pasted output against a rubric
 *  with the deterministic heuristic judge and show the criterion breakdown. */
export async function gradePlaygroundAction(formData: FormData): Promise<void> {
  const agentId = String(formData.get("agentId") ?? "");
  const owner = await requireAgentOwner(agentId);
  if (!owner) return;

  const output = String(formData.get("output") ?? "").trim().slice(0, 2000);
  const rubric = String(formData.get("rubric") ?? "").trim().slice(0, 1000);
  const verticalRaw = String(formData.get("vertical") ?? "general");
  const vertical = isVertical(verticalRaw) ? verticalRaw : "general";
  if (!output || !rubric) {
    redirect(`/dashboard/agents/${agentId}/evals?error=no_playground_input`);
  }

  const breakdown = breakdownHeuristic(output, rubric, vertical);
  const params = new URLSearchParams({
    play: "1",
    playPassed: breakdown.passed ? "1" : "0",
    playScore: String(breakdown.score),
    playBy: breakdown.by,
    playConf: String(breakdown.confidence),
    playHits: breakdown.hits.join(","),
    playMisses: breakdown.misses.join(","),
  });
  revalidatePath(`/dashboard/agents/${agentId}/evals`);
  redirect(`/dashboard/agents/${agentId}/evals?${params.toString()}`);
}
