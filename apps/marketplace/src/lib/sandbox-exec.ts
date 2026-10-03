import { execFile, spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { prisma } from "@/lib/db";

export type RunArtifactFile = { name: string; content: string };

const MAX_ARTIFACT_BYTES = 512 * 1024;

export async function collectArtifacts(outDir: string): Promise<RunArtifactFile[]> {
  const files: RunArtifactFile[] = [];
  try {
    const names = await readdir(outDir);
    for (const name of names) {
      if (name.startsWith(".")) continue;
      const content = await readFile(path.join(outDir, name), "utf8").catch(() => null);
      if (content === null) continue;
      if (Buffer.byteLength(content, "utf8") > MAX_ARTIFACT_BYTES) continue;
      files.push({ name, content });
    }
  } catch {
    /* out dir missing — runner produced no artifacts */
  }
  return files;
}

const IMAGE =
  process.env.SANDBOX_IMAGE ?? "python:3.14-slim@sha256:caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2";
const DEFAULT_TIMEOUT_MS = 25_000;
const DEFAULT_MAX_INPUT = 1200;
const MAX_CONCURRENCY = Math.max(1, Number(process.env.SANDBOX_MAX_CONCURRENCY ?? 4));

type RunnerSpec = {
  script: string;
  image?: string;
  memory?: string;
  pids?: number;
  tmpfs?: string;
  timeoutMs?: number;
  /** Longest input the run entry points pass on, in chars. */
  maxInput?: number;
};

const RUNNERS: Record<string, RunnerSpec> = {
  "inbox-zero-hero": { script: "inbox_zero_hero.py" },
  "ledger-lock": { script: "ledger_lock.py" },
  "sql-whisper": { script: "sql_whisper.py" },
  "ticket-triage-ai": { script: "ticket_triage_ai.py" },
  clausehawk: { script: "clausehawk.py" },
  // Saleha's own `saleha fix`, from the Saleha repo: its image adds Saleha,
  // git and pytest (sandbox/images/saleha-fix.Dockerfile). It runs the pasted
  // code's tests several times (baseline, search, receipt, mutation pin), so
  // it gets more room and time than the stdlib-only runners.
  "saleha-fix": {
    script: "saleha_fix.py",
    image: process.env.SALEHA_FIX_IMAGE ?? "saleha-fix:local",
    memory: "256m",
    pids: 128,
    tmpfs: "64m",
    timeoutMs: 150_000,
    // Pasted code with its tests: cut at 1200 chars, a file loses its end
    // and the fix is proven against tests the user never wrote.
    maxInput: 64_000,
  },
};

function runnerFor(slug: string): Required<RunnerSpec> {
  const spec = RUNNERS[slug];
  if (!spec) throw new Error(`no_runner_for_${slug}`);
  return {
    image: IMAGE,
    memory: "128m",
    pids: 64,
    tmpfs: "32m",
    timeoutMs: DEFAULT_TIMEOUT_MS,
    maxInput: DEFAULT_MAX_INPUT,
    ...spec,
  };
}

/** Longest input a run of this agent takes (1200 chars unless its runner needs more). */
export function inputLimit(slug: string): number {
  return hasRunner(slug) ? runnerFor(slug).maxInput : DEFAULT_MAX_INPUT;
}

function digestOf(image: string): string {
  return image.includes("@sha256:") ? image.split("@sha256:")[1] : image;
}

export function hasRunner(slug: string): boolean {
  return Object.prototype.hasOwnProperty.call(RUNNERS, slug);
}

export function runnerCount(): number {
  return Object.keys(RUNNERS).length;
}

/** Digest of the image the slug's runner uses; the default image's without a runner. */
export function imageDigest(slug?: string): string {
  return digestOf(slug && hasRunner(slug) ? runnerFor(slug).image : IMAGE);
}

/** The isolation the slug's runner really gets, as its runs print it. */
export function sandboxSpecLine(slug: string): string {
  const { image, memory, pids } = runnerFor(slug);
  const shown = image.includes("@sha256:")
    ? `${image.split("@")[0]}@sha256:${digestOf(image).slice(0, 12)}`
    : image;
  return `▸ sandbox exec: ${shown} · network=none · memory=${memory} · pids=${pids} · cap-drop=ALL · user=nobody · read-only`;
}

function sandboxDir(): string {
  return path.resolve(process.cwd(), "sandbox");
}

const INSTANCE_ID = randomBytes(8).toString("hex");
const LEASE_MS = 60_000;

let useDbLease = true;
let legacyActive = 0;
const legacyWaiters: Array<() => void> = [];

type Slot = { release: () => void };

async function ensureSlots(): Promise<void> {
  const count = await prisma.sandboxSlot.count();
  if (count >= MAX_CONCURRENCY) return;
  await prisma.sandboxSlot.createMany({
    data: Array.from({ length: MAX_CONCURRENCY - count }, (_, index) => ({ id: index })),
    skipDuplicates: true,
  });
}

// The lease outlives the run it guards: a run longer than LEASE_MS would
// otherwise hand its slot to another run while still holding the CPU.
async function acquireSlot(runMs: number): Promise<Slot> {
  const leaseMs = Math.max(LEASE_MS, runMs + 10_000);
  if (useDbLease) {
    try {
      await ensureSlots();
      const deadline = Date.now() + 120_000;
      while (Date.now() < deadline) {
        const now = new Date();
        const rows = await prisma.$queryRaw<Array<{ id: number }>>`
          UPDATE "SandboxSlot"
          SET "lockedBy" = ${INSTANCE_ID}, "lockedUntil" = ${new Date(Date.now() + leaseMs)}
          WHERE id = (
            SELECT id FROM "SandboxSlot"
            WHERE "lockedUntil" IS NULL OR "lockedUntil" < ${now}
            ORDER BY id
            LIMIT 1
            FOR UPDATE SKIP LOCKED
          )
          RETURNING id`;
        if (rows.length > 0) {
          const slotId = rows[0].id;
          return {
            release: () => {
              void prisma
                .$executeRaw`
                  UPDATE "SandboxSlot"
                  SET "lockedBy" = NULL, "lockedUntil" = NULL
                  WHERE id = ${slotId} AND "lockedBy" = ${INSTANCE_ID}`
                .catch(() => undefined);
            },
          };
        }
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
      throw new Error("sandbox_queue_timeout");
    } catch (error) {
      if (error instanceof Error && error.message === "sandbox_queue_timeout") throw error;
      useDbLease = false;
    }
  }

  while (legacyActive >= MAX_CONCURRENCY) {
    await new Promise<void>((resolve) => legacyWaiters.push(resolve));
  }
  legacyActive += 1;
  let released = false;
  return {
    release: () => {
      if (released) return;
      released = true;
      legacyActive = Math.max(0, legacyActive - 1);
      legacyWaiters.shift()?.();
    },
  };
}

export async function sandboxConcurrency(): Promise<{ active: number; max: number }> {
  if (useDbLease) {
    try {
      const active = await prisma.sandboxSlot.count({
        where: { lockedUntil: { gt: new Date() } },
      });
      return { active, max: MAX_CONCURRENCY };
    } catch {
      useDbLease = false;
    }
  }
  return { active: legacyActive, max: MAX_CONCURRENCY };
}

export async function* runScriptStream(
  slug: string,
  input: string,
  options: { timeoutMs?: number; outDir?: string } = {}
): AsyncGenerator<string> {
  const runner = runnerFor(slug);

  const timeoutMs = options.timeoutMs ?? runner.timeoutMs;
  const containerName = `saleha-run-${randomBytes(6).toString("hex")}`;
  const args = [
    "run",
    "--rm",
    "-i",
    "--name",
    containerName,
    "--network",
    "none",
    "--memory",
    runner.memory,
    "--cpus",
    "1",
    "--pids-limit",
    String(runner.pids),
    "--read-only",
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--user",
    "65534:65534",
    "--tmpfs",
    `/tmp:size=${runner.tmpfs}`,
    "--mount",
    `type=bind,src=${sandboxDir()},dst=/agent,readonly`,
  ];
  if (options.outDir) {
    args.push("--mount", `type=bind,src=${options.outDir},dst=/out`);
  }
  // An image without a pinned digest is a local build (saleha-fix:local):
  // when it is missing, fail instead of pulling whatever a registry serves
  // under that tag.
  if (!runner.image.includes("@sha256:")) args.push("--pull", "never");
  args.push("-w", "/agent", runner.image, "python3", `runners/${runner.script}`);

  const slot = await acquireSlot(timeoutMs);

  const child = spawn("docker", args, { windowsHide: true });
  const queue: string[] = [];
  let notify: (() => void) | null = null;
  let done = false;
  let exitCode: number | null = null;
  let failure: Error | null = null;
  let buffer = "";
  let stderr = "";

  const wake = () => {
    const resolve = notify;
    notify = null;
    resolve?.();
  };

  child.stdout?.setEncoding("utf8");
  child.stdout?.on("data", (chunk: string) => {
    buffer += chunk;
    let index = buffer.indexOf("\n");
    while (index >= 0) {
      queue.push(buffer.slice(0, index).replace(/\r$/, ""));
      buffer = buffer.slice(index + 1);
      index = buffer.indexOf("\n");
    }
    wake();
  });
  child.stderr?.setEncoding("utf8");
  child.stderr?.on("data", (chunk: string) => {
    stderr += chunk;
  });
  child.on("error", (error) => {
    failure = error;
    done = true;
    wake();
  });
  child.on("close", (code) => {
    if (buffer) {
      queue.push(buffer.replace(/\r$/, ""));
      buffer = "";
    }
    exitCode = code;
    done = true;
    wake();
  });

  const timer = setTimeout(() => {
    failure = new Error("sandbox_timeout");
    child.kill();
    execFile(
      "docker",
      ["rm", "-f", containerName],
      { windowsHide: true },
      () => undefined
    );
  }, timeoutMs);

  try {
    child.stdin?.on("error", () => undefined);
    child.stdin?.write(input);
    child.stdin?.end();
  } catch {
    /* docker may exit before stdin is ready */
  }

  try {
    while (true) {
      while (queue.length > 0) {
        yield queue.shift() as string;
      }
      if (done) break;
      await new Promise<void>((resolve) => {
        notify = resolve;
      });
    }
    while (queue.length > 0) {
      yield queue.shift() as string;
    }
    if (failure) throw failure;
    if (exitCode !== 0) {
      const tail = stderr.trim().split("\n").slice(-3).join(" · ");
      throw new Error(tail || `sandbox_exit_${exitCode}`);
    }
  } finally {
    clearTimeout(timer);
    if (exitCode === null && !failure) child.kill();
    slot.release();
  }
}

export async function runScript(
  slug: string,
  input: string,
  options: { timeoutMs?: number; outDir?: string } = {}
): Promise<string> {
  const lines: string[] = [];
  for await (const line of runScriptStream(slug, input, options)) {
    lines.push(line);
  }
  return lines.join("\n");
}
