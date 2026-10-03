import { createHash, createHmac, timingSafeEqual } from "node:crypto";

export type X402Config = {
  payTo: string;
  network: string;
  asset: string;
  assetSymbol: string;
  decimals: number;
  facilitatorUrl: string | null;
};

const DEFAULT_NETWORK = "eip155:84532";
const DEFAULT_ASSET = "0x036CbD53842c5426634e7929541eC2318f3dCF7e";
const MAX_TIMEOUT_SECONDS = 600;

export function getX402Config(): X402Config | null {
  const payTo = process.env.X402_PAY_TO ?? "";
  if (!/^0x[a-fA-F0-9]{40}$/.test(payTo)) return null;
  const decimals = Number(process.env.X402_ASSET_DECIMALS ?? 6);
  return {
    payTo,
    network: process.env.X402_NETWORK || DEFAULT_NETWORK,
    asset: process.env.X402_ASSET || DEFAULT_ASSET,
    assetSymbol: process.env.X402_ASSET_SYMBOL || "USDC",
    decimals: Number.isFinite(decimals) && decimals >= 2 && decimals <= 18 ? decimals : 6,
    facilitatorUrl: (process.env.X402_FACILITATOR_URL || "").replace(/\/+$/, "") || null,
  };
}

function scaleFactor(decimals: number): bigint {
  return BigInt(Math.round(Math.pow(10, decimals - 2)));
}

export function centsToAtomic(cents: number, decimals: number): string {
  return (BigInt(Math.round(cents)) * scaleFactor(decimals)).toString();
}

export function atomicToCents(atomic: string, decimals: number): number {
  try {
    return Number(BigInt(atomic) / scaleFactor(decimals));
  } catch {
    return 0;
  }
}

type Resource = {
  url: string;
  description: string;
  mimeType: string;
  serviceName: string;
  tags?: string[];
};

export type AcceptsEntry = {
  scheme: "exact";
  network: string;
  maxTimeoutSeconds: number;
  asset: string;
  payTo: string;
  amount: string;
  resource: Resource;
  extra: { name: string; version: string };
};

export type PaymentRequiredV2 = {
  x402Version: 2;
  error?: string;
  resource: Resource;
  accepts: AcceptsEntry[];
};

export type ChallengeInput = {
  config: X402Config;
  amountCents: number;
  resourceUrl: string;
  description: string;
  serviceName: string;
  tags?: string[];
};

function buildResource(input: ChallengeInput): Resource {
  return {
    url: input.resourceUrl,
    description: input.description,
    mimeType: "application/x-ndjson",
    serviceName: input.serviceName,
    ...(input.tags && input.tags.length ? { tags: input.tags } : {}),
  };
}

export function buildAcceptsEntry(input: ChallengeInput): AcceptsEntry {
  return {
    scheme: "exact",
    network: input.config.network,
    maxTimeoutSeconds: MAX_TIMEOUT_SECONDS,
    asset: input.config.asset,
    payTo: input.config.payTo,
    amount: centsToAtomic(input.amountCents, input.config.decimals),
    resource: buildResource(input),
    extra: { name: input.config.assetSymbol, version: "2" },
  };
}

export function buildPaymentRequired(
  input: ChallengeInput,
  error?: string
): PaymentRequiredV2 {
  return {
    x402Version: 2,
    ...(error ? { error } : {}),
    resource: buildResource(input),
    accepts: [buildAcceptsEntry(input)],
  };
}

function legacyNetworkAlias(network: string): string {
  const map: Record<string, string> = {
    "eip155:84532": "base-sepolia",
    "eip155:8453": "base",
  };
  return map[network] ?? network;
}

function networkMatches(provided: string | undefined, expected: string): boolean {
  if (!provided) return false;
  const normalize = (value: string): string => {
    const lower = value.toLowerCase();
    if (lower === "base-sepolia") return "eip155:84532";
    if (lower === "base") return "eip155:8453";
    return lower;
  };
  return normalize(provided) === normalize(expected);
}

function encodeHeader(value: unknown): string {
  return Buffer.from(JSON.stringify(value), "utf8").toString("base64");
}

function decodeHeader(raw: string | null): unknown | null {
  if (!raw) return null;
  try {
    const json = Buffer.from(raw, "base64").toString("utf8");
    return JSON.parse(json);
  } catch {
    return null;
  }
}

type V1Body = {
  x402Version: 1;
  accepts: Array<{
    scheme: string;
    network: string;
    maxAmountRequired: string;
    asset: string;
    payTo: string;
    maxTimeoutSeconds: number;
    resource: string;
    description: string;
    mimeType: string;
    extra: { name: string; version: string };
  }>;
  resource: string;
};

function buildV1Body(input: ChallengeInput): V1Body {
  return {
    x402Version: 1,
    accepts: [
      {
        scheme: "exact",
        network: legacyNetworkAlias(input.config.network),
        maxAmountRequired: centsToAtomic(input.amountCents, input.config.decimals),
        asset: input.config.asset,
        payTo: input.config.payTo,
        maxTimeoutSeconds: MAX_TIMEOUT_SECONDS,
        resource: input.resourceUrl,
        description: input.description,
        mimeType: "application/x-ndjson",
        extra: { name: input.config.assetSymbol, version: "2" },
      },
    ],
    resource: input.resourceUrl,
  };
}

export function paymentRequiredResponse(
  input: ChallengeInput,
  failure?: string
): Response {
  const v2 = buildPaymentRequired(input, failure);
  const v1 = buildV1Body(input);
  const headers: Record<string, string> = {
    "content-type": "application/json; charset=utf-8",
    "PAYMENT-REQUIRED": encodeHeader(v2),
  };
  if (failure) {
    headers["PAYMENT-RESPONSE"] = encodeHeader({
      x402Version: 2,
      success: false,
      error: failure,
      network: input.config.network,
      payer: "",
      transaction: "",
    });
    headers["X-PAYMENT-RESPONSE"] = encodeHeader({
      x402Version: 1,
      success: false,
      errorReason: failure,
      network: legacyNetworkAlias(input.config.network),
      payer: "",
      transaction: "",
    });
  }
  return Response.json(
    { ok: false, error: failure ?? "payment_required", ...v1 },
    { status: 402, headers }
  );
}

type Authorization = {
  from?: string;
  to?: string;
  value?: string;
  validAfter?: string | number;
  validBefore?: string | number;
  nonce?: string;
};

type PaymentPayload = {
  x402Version?: number;
  scheme?: string;
  network?: string;
  payload?: { signature?: string; authorization?: Authorization };
};

export type VerifiedPayment = {
  payer: string;
  nonce: string;
  amount: string;
  amountCents: number;
  network: string;
  asset: string;
  txHash: string;
  testMode: boolean;
};

export function paymentResponseHeaders(
  config: X402Config,
  payment: VerifiedPayment
): Record<string, string> {
  return {
    "PAYMENT-RESPONSE": encodeHeader({
      x402Version: 2,
      success: true,
      network: payment.network,
      payer: payment.payer,
      transaction: payment.txHash,
    }),
    "X-PAYMENT-RESPONSE": encodeHeader({
      x402Version: 1,
      success: true,
      network: legacyNetworkAlias(payment.network),
      payer: payment.payer,
      transaction: payment.txHash,
    }),
  };
}

function expectedTestSignature(
  secret: string,
  network: string,
  asset: string,
  authorization: Authorization
): string {
  const message = [
    network.toLowerCase(),
    asset.toLowerCase(),
    (authorization.from ?? "").toLowerCase(),
    (authorization.to ?? "").toLowerCase(),
    authorization.value ?? "",
    authorization.nonce ?? "",
  ].join("|");
  return createHmac("sha256", secret).update(message).digest("hex");
}

function signaturesEqual(a: string, b: string): boolean {
  const left = Buffer.from(a.replace(/^0x/, ""), "hex");
  const right = Buffer.from(b.replace(/^0x/, ""), "hex");
  if (left.length === 0 || left.length !== right.length) return false;
  return timingSafeEqual(left, right);
}

async function facilitatorPost(
  url: string,
  body: Record<string, unknown>
): Promise<{ ok: boolean; status: number; data: Record<string, unknown> | null }> {
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(8000),
    });
    const data = (await response.json().catch(() => null)) as Record<
      string,
      unknown
    > | null;
    return { ok: response.ok, status: response.status, data };
  } catch {
    return { ok: false, status: 0, data: null };
  }
}

export async function verifyAndSettlePayment(options: {
  config: X402Config;
  raw: string;
  input: ChallengeInput;
}): Promise<{ ok: true; payment: VerifiedPayment } | { ok: false; reason: string }> {
  const { config, input } = options;
  const decoded = decodeHeader(options.raw) as PaymentPayload | null;
  if (!decoded || typeof decoded !== "object") {
    return { ok: false, reason: "malformed_payload" };
  }
  if (decoded.scheme !== "exact") {
    return { ok: false, reason: "unsupported_scheme" };
  }
  const authorization = decoded.payload?.authorization;
  const signature = decoded.payload?.signature;
  if (!authorization || !signature || !authorization.from || !authorization.nonce) {
    return { ok: false, reason: "malformed_payload" };
  }
  if (!networkMatches(decoded.network, config.network)) {
    return { ok: false, reason: "wrong_network" };
  }
  if ((authorization.to ?? "").toLowerCase() !== config.payTo.toLowerCase()) {
    return { ok: false, reason: "wrong_payto" };
  }
  const value = authorization.value ?? "";
  if (!/^\d+$/.test(value)) {
    return { ok: false, reason: "malformed_payload" };
  }
  const required = centsToAtomic(input.amountCents, config.decimals);
  if (BigInt(value) < BigInt(required)) {
    return { ok: false, reason: "insufficient_amount" };
  }
  const nowSec = Math.floor(Date.now() / 1000);
  const validAfter = Number(authorization.validAfter ?? 0);
  const validBefore = Number(authorization.validBefore ?? 0);
  if (Number.isFinite(validAfter) && validAfter > 0 && nowSec < validAfter) {
    return { ok: false, reason: "not_yet_valid" };
  }
  if (Number.isFinite(validBefore) && validBefore > 0 && nowSec > validBefore) {
    return { ok: false, reason: "expired" };
  }

  const requirements = buildAcceptsEntry(input);
  const network = config.network;
  const asset = config.asset;

  if (config.facilitatorUrl) {
    const verify = await facilitatorPost(`${config.facilitatorUrl}/verify`, {
      x402Version: 2,
      paymentPayload: decoded,
      paymentRequirements: requirements,
    });
    if (!verify.ok || !verify.data?.isValid) {
      const reason =
        (verify.data?.invalidReason as string | undefined) ??
        `facilitator_verify_${verify.status || "failed"}`;
      return { ok: false, reason };
    }
    const settle = await facilitatorPost(`${config.facilitatorUrl}/settle`, {
      x402Version: 2,
      paymentPayload: decoded,
      paymentRequirements: requirements,
    });
    if (!settle.ok || settle.data?.success !== true) {
      const reason =
        (settle.data?.error as string | undefined) ??
        `facilitator_settle_${settle.status || "failed"}`;
      return { ok: false, reason };
    }
    return {
      ok: true,
      payment: {
        payer: authorization.from,
        nonce: authorization.nonce,
        amount: value,
        amountCents: atomicToCents(value, config.decimals),
        network,
        asset,
        txHash: String(settle.data.transaction ?? ""),
        testMode: false,
      },
    };
  }

  const expected = expectedTestSignature(
    process.env.AUTH_SECRET ?? "",
    network,
    asset,
    authorization
  );
  if (!signaturesEqual(signature, expected)) {
    return { ok: false, reason: "invalid_signature" };
  }
  const txHash = `0x${createHash("sha256")
    .update(`x402-test:${network}:${authorization.nonce}`)
    .digest("hex")}`;
  return {
    ok: true,
    payment: {
      payer: authorization.from,
      nonce: authorization.nonce,
      amount: value,
      amountCents: atomicToCents(value, config.decimals),
      network,
      asset,
      txHash,
      testMode: true,
    },
  };
}
