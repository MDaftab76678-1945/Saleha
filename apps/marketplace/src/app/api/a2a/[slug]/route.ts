import type { NextRequest } from "next/server";
import { RPC, rpcError, rpcId, rpcHttpResponse, rpcResult, type RpcRequest } from "@/lib/jsonrpc";
import { authorizeWrappedRun, checkWrappedSpendCap, performWrappedRun } from "@/lib/wrappers";
import { inputLimit } from "@/lib/sandbox-exec";

export const dynamic = "force-dynamic";

function extractText(params: unknown, limit: number): string {
  const message = (params as { message?: { parts?: unknown } } | null | undefined)?.message;
  const parts = Array.isArray(message?.parts) ? message.parts : [];
  const texts: string[] = [];
  for (const part of parts) {
    if (!part || typeof part !== "object") continue;
    const p = part as { type?: unknown; kind?: unknown; text?: unknown };
    if ((p.type === "text" || p.kind === "text") && typeof p.text === "string") {
      texts.push(p.text);
    }
  }
  return texts.join("\n").trim().slice(0, limit);
}

export async function GET() {
  return new Response(null, { status: 405, headers: { allow: "POST" } });
}

export async function POST(
  request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const { slug } = await ctx.params;

  const authz = await authorizeWrappedRun(request, slug, "a2a");
  if (!authz.ok) return authz.response;
  const { agent, key } = authz;

  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return rpcHttpResponse(rpcError(null, RPC.parse, "Parse error"), 400);
  }
  if (Array.isArray(payload) || !payload || typeof payload !== "object") {
    return rpcHttpResponse(rpcError(null, RPC.invalidRequest, "Invalid request"), 400);
  }
  const rpc = payload as RpcRequest;
  if (typeof rpc.method !== "string") {
    return rpcHttpResponse(rpcError(rpcId(rpc), RPC.invalidRequest, "Invalid request"), 400);
  }
  const id = rpcId(rpc);

  switch (rpc.method) {
    case "ping":
      return rpcHttpResponse(rpcResult(id, {}));

    case "message/send": {
      const text = extractText(rpc.params, inputLimit(slug));
      if (!text) {
        return rpcHttpResponse(
          rpcError(id, RPC.invalidParams, "message.parts must include a text part")
        );
      }

      const gated = checkWrappedSpendCap(agent, text, key);
      if (gated) return gated;

      try {
        const { runId, output, durationMs, real } = await performWrappedRun(agent, text, key);
        return rpcHttpResponse(
          rpcResult(id, {
            kind: "task",
            id: `task_${runId}`,
            sessionId: runId,
            status: { state: "completed" },
            artifacts: [
              { artifactId: "1", name: "result", parts: [{ type: "text", text: output }] },
            ],
            metadata: {
              agentSlug: agent.slug,
              durationMs,
              sandboxMode: real ? "REAL" : "SIMULATED",
            },
          })
        );
      } catch (error) {
        const message = error instanceof Error ? error.message : "run_failed";
        return rpcHttpResponse(rpcError(id, RPC.server, "run_failed", { message }));
      }
    }

    default:
      if (rpc.method.startsWith("notifications/")) return new Response(null, { status: 202 });
      return rpcHttpResponse(rpcError(id, RPC.methodNotFound, `Method not found: ${rpc.method}`));
  }
}
