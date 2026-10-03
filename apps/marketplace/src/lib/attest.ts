import { createHmac } from "node:crypto";
import { imageDigest } from "@/lib/sandbox-exec";

export type AttestInput = {
  durationMs: number;
  output: string;
  /** The agent whose runner made the output: its image digest is what is signed. */
  slug?: string;
};

function secret(): string {
  return process.env.ATTEST_SECRET ?? process.env.AUTH_SECRET ?? "saleha-dev-secret";
}

export function attestRun(input: AttestInput): string {
  return createHmac("sha256", secret())
    .update(`${imageDigest(input.slug)}|${input.durationMs}|${input.output}`)
    .digest("hex");
}

export function verifyAttestation(
  stored: string,
  input: AttestInput
): { ok: boolean; recomputed: string } {
  const recomputed = attestRun(input);
  return { ok: stored === recomputed, recomputed };
}
