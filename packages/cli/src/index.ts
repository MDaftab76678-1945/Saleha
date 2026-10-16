#!/usr/bin/env node
import { readFileSync, existsSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { parseManifest } from "@saleha/manifest";

const VERSION = "0.1.0";

function printHelp(): void {
  console.log(`Saleha CLI v${VERSION}

Usage:
  saleha <command> [options]

Commands:
  validate <file>   Validate an agent manifest (YAML or JSON)
  bump <file>       Increment the patch version of a manifest in place
  search <query>    Search the Saleha registry for agents
  info <slug>       Show registry details for an agent
  whoami            Show the account tied to your SALEHA_API_KEY
  publish <file>    Create or update a listing from a manifest

Environment:
  SALEHA_URL        Registry base URL (default: http://localhost:3000)
  SALEHA_API_KEY    API key for authenticated commands

Options:
  -h, --help        Show this help
  -v, --version     Show CLI version
`);
}

function apiBase(): string {
  return (process.env.SALEHA_URL ?? "http://localhost:3000").replace(/\/$/, "");
}

async function apiGet(path: string): Promise<unknown> {
  const response = await fetch(`${apiBase()}${path}`);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(`Registry responded ${response.status}${body?.error ? ` (${body.error})` : ""}`);
  }
  return response.json();
}

function pad(text: string, width: number): string {
  return text.length >= width ? text.slice(0, width - 1) + "…" : text.padEnd(width);
}

function loadRaw(path: string): string {
  return readFileSync(path, "utf8");
}

async function main(): Promise<void> {
  const [command, ...args] = process.argv.slice(2);

  if (!command || command === "-h" || command === "--help") {
    printHelp();
    return;
  }

  if (command === "-v" || command === "--version" || command === "version") {
    console.log(VERSION);
    return;
  }

  if (command === "validate") {
    const file = args[0];
    if (!file) {
      console.error("Error: provide a manifest file, e.g. saleha validate ./saleha.yaml");
      process.exitCode = 1;
      return;
    }
    const path = resolve(process.cwd(), file);
    if (!existsSync(path)) {
      console.error(`Error: file not found: ${path}`);
      process.exitCode = 1;
      return;
    }

    const result = parseManifest(loadRaw(path));
    // "errors" in result rather than !result.success: this package compiles
    // with strict:false, where narrowing a union through a boolean literal
    // does not reliably discard the success branch.
    if (!result.success || "errors" in result) {
      console.error("Invalid manifest:");
      const errors = "errors" in result ? result.errors : ["Unknown parse failure"];
      for (const error of errors) console.error(`  - ${error}`);
      process.exitCode = 1;
      return;
    }
    console.log(`OK: ${result.data.name}@${result.data.version} is a valid manifest`);
    console.log(`    runtime: ${result.data.runtime} · tools: ${result.data.tools.length}`);
    return;
  }

  if (command === "bump") {
    const file = args[0];
    if (!file) {
      console.error("Error: provide a manifest file, e.g. saleha bump ./saleha.yaml");
      process.exitCode = 1;
      return;
    }
    const path = resolve(process.cwd(), file);
    if (!existsSync(path)) {
      console.error(`Error: file not found: ${path}`);
      process.exitCode = 1;
      return;
    }

    const raw = loadRaw(path);
    const result = parseManifest(raw);
    if (!result.success || "errors" in result) {
      console.error("Cannot bump an invalid manifest:");
      const errors = "errors" in result ? result.errors : ["Unknown parse failure"];
      for (const error of errors) console.error(`  - ${error}`);
      process.exitCode = 1;
      return;
    }

    const [major, minor, patch] = result.data.version.split(".").map(Number);
    const next = `${major}.${minor}.${patch + 1}`;
    const updated = raw.replace(
      new RegExp(`^version:\\s*["']?${result.data.version}["']?`, "m"),
      `version: ${next}`
    );
    writeFileSync(path, updated, "utf8");
    console.log(`Bumped ${result.data.name}: ${result.data.version} → ${next}`);
    return;
  }

  if (command === "search") {
    const query = args.join(" ").trim();
    if (!query) {
      console.error('Error: provide a search query, e.g. saleha search "email triage"');
      process.exitCode = 1;
      return;
    }

    try {
      const body = (await apiGet(
        `/api/agents?limit=10&q=${encodeURIComponent(query)}`
      )) as {
        ok: boolean;
        data: {
          agents: {
            slug: string;
            name: string;
            tagline: string;
            pricing: string;
            priceCents: number | null;
            downloads: number;
            ratingAverage: number;
            verified: boolean;
          }[];
          pagination: { total: number };
        };
      };

      if (!body.ok || body.data.agents.length === 0) {
        console.log(`No agents found for "${query}"`);
        return;
      }

      console.log(`${body.data.pagination.total} result(s) for "${query}"\n`);
      console.log(`${pad("SLUG", 24)} ${pad("NAME", 22)} ${pad("PRICE", 8)} RATING  INSTALLS`);
      for (const agent of body.data.agents) {
        const price =
          agent.pricing === "FREE"
            ? "free"
            : agent.pricing === "SUBSCRIPTION"
              ? `$${((agent.priceCents ?? 0) / 100).toFixed(0)}/mo`
              : `$${((agent.priceCents ?? 0) / 100).toFixed(0)}`;
        console.log(
          `${pad(agent.slug, 24)} ${pad(agent.name, 22)} ${pad(price, 8)} ${pad(
            `${agent.ratingAverage.toFixed(1)}★`,
            7
          )} ${agent.downloads}`
        );
      }
      console.log(`\nDetails: saleha info <slug>`);
    } catch (error) {
      console.error(`Error: ${(error as Error).message}`);
      process.exitCode = 1;
    }
    return;
  }

  if (command === "info") {
    const slug = args[0];
    if (!slug) {
      console.error("Error: provide an agent slug, e.g. saleha info inbox-zero-hero");
      process.exitCode = 1;
      return;
    }

    try {
      const body = (await apiGet(`/api/agents/${encodeURIComponent(slug)}`)) as {
        ok: boolean;
        data: {
          name: string;
          tagline: string;
          version: string;
          pricing: string;
          priceCents: number | null;
          currency: string;
          installCommand: string;
          downloads: number;
          ratingAverage: number;
          ratingCount: number;
          verified: boolean;
          riskLevel: string | null;
          riskScore: number | null;
          seller: { name: string };
          category: { name: string };
          tags: string[];
        };
      };

      if (!body.ok) {
        console.error(`Agent not found: ${slug}`);
        process.exitCode = 1;
        return;
      }

      const agent = body.data;
      const price =
        agent.pricing === "FREE"
          ? "free"
          : `${(agent.priceCents ?? 0) / 100}${agent.pricing === "SUBSCRIPTION" ? "/mo" : ""} ${agent.currency ?? ""}`.trim();

      console.log(`${agent.name} v${agent.version}`);
      console.log(`  ${agent.tagline}`);
      console.log(`  seller:    ${agent.seller.name}`);
      console.log(`  category:  ${agent.category.name}`);
      console.log(`  price:     ${price}`);
      console.log(`  risk:      ${agent.riskLevel ?? "n/a"}${agent.riskScore != null ? ` (${agent.riskScore}/100)` : ""}`);
      console.log(`  rating:    ${agent.ratingAverage.toFixed(1)}★ from ${agent.ratingCount} reviews`);
      console.log(`  installs:  ${agent.downloads}`);
      console.log(`  verified:  ${agent.verified ? "yes" : "no"}`);
      console.log(`  tags:      ${agent.tags.join(", ") || "—"}`);
      console.log(`  install:   ${agent.installCommand}`);
    } catch (error) {
      console.error(`Error: ${(error as Error).message}`);
      process.exitCode = 1;
    }
    return;
  }

  if (command === "whoami" || command === "publish") {
    console.error(
      `The "${command}" command requires a Saleha API key. Set SALEHA_API_KEY and try again (server API lands in a later phase).`
    );
    process.exitCode = 1;
    return;
  }

  console.error(`Unknown command: ${command}`);
  printHelp();
  process.exitCode = 1;
}

main();
