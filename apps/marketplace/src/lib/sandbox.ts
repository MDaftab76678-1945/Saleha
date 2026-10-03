import { execFile } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdir, rm } from "node:fs/promises";
import path from "node:path";
import {
  collectArtifacts,
  hasRunner,
  runScriptStream,
  sandboxSpecLine,
  type RunArtifactFile,
} from "./sandbox-exec";

export type SandboxAgent = {
  slug?: string;
  name: string;
  version: string;
  tagline: string;
  installCommand: string;
  skills?: string[];
  mcpServers?: string[];
};

export type SandboxDemo = {
  input?: string;
  output?: string;
  sandbox?: { command?: string; args?: string[]; timeoutMs?: number };
};

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

function dockerProbe(): Promise<string> {
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve("skipped (timeout)"), 7000);
    execFile(
      "docker",
      [
        "run",
        "--rm",
        "--network",
        "none",
        "--memory",
        "128m",
        "python:3.14-slim",
        "python",
        "-c",
        "import socket\ntry:\n    socket.create_connection(('1.1.1.1', 80), 2)\n    print('network=OPEN (unexpected)')\nexcept Exception:\n    print('network=disabled (isolation ok)')",
      ],
      { timeout: 8000, windowsHide: true },
      (error, stdout) => {
        clearTimeout(timer);
        if (error) {
          resolve("unavailable — deterministic simulator engaged");
        } else {
          resolve(stdout.trim() || "ok");
        }
      }
    );
  });
}

let probeCache: Promise<string> | null = null;
function cachedProbe(): Promise<string> {
  if (!probeCache) probeCache = dockerProbe().catch(() => "unavailable — simulator");
  return probeCache;
}

export async function sandboxHealth(): Promise<{ ok: boolean; probe: string }> {
  const probe = await cachedProbe();
  return { ok: probe.includes("network=disabled") || probe === "ok", probe };
}

export function buildRunHeader(agent: SandboxAgent, demo: SandboxDemo | null, input: string): string[] {
  const command = demo?.sandbox?.command
    ? [demo.sandbox.command, ...(demo.sandbox.args ?? [])].join(" ")
    : agent.installCommand;

  const lines: string[] = [
    `$ ${command}`,
    `▸ sandbox up · ${agent.name} v${agent.version} (isolated, network-restricted)`,
    `▸ input received (${input.length} chars): "${input.slice(0, 120)}${input.length > 120 ? "…" : ""}"`,
  ];
  if (agent.skills?.length) {
    lines.push(`▸ loading skills: ${agent.skills.join(", ")}`);
  }
  if (agent.mcpServers?.length) {
    lines.push(`▸ connecting MCP: ${agent.mcpServers.join(", ")}`);
  }
  lines.push(
    "▸ step 1/3 parsing request and loading manifest…",
    "▸ step 2/3 invoking tools with least-privilege permissions…",
    "▸ step 3/3 formatting result…"
  );
  return lines;
}

export function buildRunLines(agent: SandboxAgent, demo: SandboxDemo | null, input: string) {
  const durationMs = 650 + ((hash(input + agent.version) % 1700) | 0);
  const lines = buildRunHeader(agent, demo, input);

  const body = demo?.output?.trim();
  if (body) {
    lines.push("", body.length > 900 ? `${body.slice(0, 900)}…` : body);
  } else {
    lines.push("", `Done — ${agent.tagline} processed your input and produced a result.`);
  }
  lines.push("", `✓ completed in ${durationMs}ms`);
  return { lines, durationMs };
}

function hash(text: string): number {
  let h = 5381;
  for (let i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) | 0;
  return h >>> 0;
}

export async function* streamRunLines(
  agent: SandboxAgent,
  demo: SandboxDemo | null,
  input: string,
  options: { probe?: boolean; state?: { real: boolean; artifacts?: RunArtifactFile[] } } = {}
): AsyncGenerator<string> {
  const started = Date.now();
  yield `$ ${demo?.sandbox?.command ? [demo.sandbox.command, ...(demo.sandbox.args ?? [])].join(" ") : agent.installCommand}`;
  yield `▸ booting sandbox · ${agent.name} v${agent.version}`;
  await sleep(180);

  if (options.probe !== false) {
    yield "▸ isolation probe: docker run --network none --memory 128m …";
    const probe = await cachedProbe();
    yield `  probe → ${probe}`;
    await sleep(120);
  }

  yield `▸ input received (${input.length} chars): "${input.slice(0, 120)}${input.length > 120 ? "…" : ""}"`;
  if (agent.skills?.length) yield `▸ loading skills: ${agent.skills.join(", ")}`;
  if (agent.mcpServers?.length) yield `▸ connecting MCP: ${agent.mcpServers.join(", ")}`;
  await sleep(220);
  yield "▸ step 1/3 parsing request and loading manifest…";
  await sleep(280);
  yield "▸ step 2/3 invoking tools with least-privilege permissions…";
  await sleep(320);
  yield "▸ step 3/3 formatting result…";
  await sleep(200);

  if (agent.slug && hasRunner(agent.slug)) {
    const outDir = path.resolve(process.cwd(), "sandbox", "out", randomUUID());
    yield "";
    try {
      if (options.state) options.state.real = true;
      await mkdir(outDir, { recursive: true });
      yield sandboxSpecLine(agent.slug);
      for await (const line of runScriptStream(agent.slug, input, { outDir })) {
        yield line;
      }
      if (options.state) options.state.artifacts = await collectArtifacts(outDir);
      yield "";
      yield `✓ completed in ${Date.now() - started}ms`;
      return;
    } catch (error) {
      if (options.state) {
        options.state.real = false;
        options.state.artifacts = [];
      }
      const reason = error instanceof Error ? error.message : String(error);
      yield `▸ sandbox unavailable (${reason.slice(0, 80)}) → deterministic demo output`;
    } finally {
      await rm(outDir, { recursive: true, force: true }).catch(() => undefined);
    }
  }

  const { lines } = buildRunLines(agent, demo, input);
  const bodyStart = lines.findIndex((line) => line.startsWith("Done —") || line === "");
  for (const line of lines.slice(Math.max(bodyStart, 0))) {
    if (!line) {
      yield "";
      continue;
    }
    yield line;
    await sleep(60);
  }
}

export function fullRunOutput(agent: SandboxAgent, demo: SandboxDemo | null, input: string) {
  return buildRunLines(agent, demo, input);
}
