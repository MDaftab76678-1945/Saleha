import { createHash, randomBytes } from "node:crypto";
import { promises as fs, existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { prisma } from "@/lib/db";

export type IssuedCloudKey = {
  key: string;
  hashPrefix: string;
  label: string;
  callsPerDay: number;
  tokensPerDay: number;
  createdAt: string;
};

export function getSalehaHome(): string {
  return process.env.SALEHA_HOME || path.join(os.homedir(), ".saleha");
}

export async function issueCloudKey(options: {
  label: string;
  callsPerDay?: number;
  tokensPerDay?: number;
  homeDir?: string;
}): Promise<IssuedCloudKey> {
  const label = options.label.trim() || "marketplace";
  const callsPerDay = options.callsPerDay ?? 500;
  const tokensPerDay = options.tokensPerDay ?? 2_000_000;

  // Try HTTP server if SALEHA_CLOUD_URL is configured
  const cloudUrl = process.env.SALEHA_CLOUD_URL?.replace(/\/+$/, "");
  if (cloudUrl) {
    try {
      const adminKey = process.env.SALEHA_CLOUD_ADMIN_KEY || "";
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (adminKey) headers["Authorization"] = `Bearer ${adminKey}`;

      const res = await fetch(`${cloudUrl}/v1/cloud/keys/issue`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          label,
          calls_per_day: callsPerDay,
          tokens_per_day: tokensPerDay,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.key && data.hash_prefix) {
          return {
            key: data.key,
            hashPrefix: data.hash_prefix,
            label: data.label || label,
            callsPerDay: data.calls_per_day || callsPerDay,
            tokensPerDay: data.tokens_per_day || tokensPerDay,
            createdAt: data.created_at || new Date().toISOString(),
          };
        }
      }
    } catch {
      // Fall through to local file store
    }
  }

  // Local file store (~/.saleha/cloud_keys.json)
  const home = options.homeDir || getSalehaHome();
  const keysPath = path.join(home, "cloud_keys.json");
  const tmpPath = path.join(home, `cloud_keys.${randomBytes(4).toString("hex")}.tmp`);

  const token = `sk-saleha-${randomBytes(24).toString("base64url")}`;
  const digest = createHash("sha256").update(token).digest("hex");
  const createdAt = new Date().toISOString();

  const record = {
    label,
    created_at: createdAt,
    calls_per_day: callsPerDay,
    tokens_per_day: tokensPerDay,
    revoked: false,
  };

  await fs.mkdir(home, { recursive: true });

  let store: { keys: Record<string, unknown> } = { keys: {} };
  if (existsSync(keysPath)) {
    try {
      const raw = await fs.readFile(keysPath, "utf-8");
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.keys === "object") {
        store = parsed;
      }
    } catch {
      store = { keys: {} };
    }
  }

  store.keys[digest] = record;
  await fs.writeFile(tmpPath, JSON.stringify(store, null, 2), "utf-8");
  await fs.rename(tmpPath, keysPath);

  return {
    key: token,
    hashPrefix: digest.slice(0, 12),
    label,
    callsPerDay,
    tokensPerDay,
    createdAt,
  };
}

export async function issueCloudKeyForPurchase(
  purchaseId: string,
  buyerId: string,
  customLabel?: string
): Promise<IssuedCloudKey> {
  const label = customLabel || `purchase:${purchaseId}`;
  const issued = await issueCloudKey({ label });

  try {
    const keyHash = createHash("sha256").update(issued.key).digest("hex");
    await prisma.apiKey.create({
      data: {
        name: `Saleha Cloud (${purchaseId.slice(-8)})`,
        keyPrefix: issued.key.slice(0, 18),
        keyHash,
        userId: buyerId,
        rateLimitPerMin: 60,
      },
    });
  } catch {
    // Non-fatal if database is not available; key is recorded in cloud_keys.json
  }

  return issued;
}
