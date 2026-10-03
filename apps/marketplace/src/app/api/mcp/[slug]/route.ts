import type { NextRequest } from "next/server";
import { inputLimit } from "@/lib/sandbox-exec";
import { RPC, rpcError, rpcId, rpcHttpResponse, rpcResult, type RpcRequest } from "@/lib/jsonrpc";
import {
  authorizeWrappedRun,
  checkWrappedSpendCap,
  performWrappedRun,
  type WrappedAgent,
} from "@/lib/wrappers";

export const dynamic = "force-dynamic";

const PROTOCOL_VERSION = "2025-06-18";

function agentTool(agent: WrappedAgent) {
  return {
    name: "run_agent",
    description: `Run the ${agent.name} agent: ${agent.tagline}`,
    inputSchema: {
      type: "object",
      properties: {
        input: { type: "string", description: "Prompt / task for the agent" },
      },
      required: ["input"],
    },
  };
}

export async function GET() {
  return new Response(null, { status: 405, headers: { allow: "POST" } });
}

export async function DELETE() {
  return new Response(null, { status: 405, headers: { allow: "POST" } });
}

export async function POST(
  request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const { slug } = await ctx.params;

  const authz = await authorizeWrappedRun(request, slug, "mcp");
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
    case "initialize": {
      const params = (rpc.params ?? {}) as { protocolVersion?: unknown };
      return rpcHttpResponse(
        rpcResult(id, {
          protocolVersion:
            typeof params.protocolVersion === "string" ? params.protocolVersion : PROTOCOL_VERSION,
          capabilities: { tools: { listChanged: false } },
          serverInfo: { name: `saleha-${agent.slug}`, version: agent.version },
          instructions: `Saleha auto-wrapper for ${agent.name}. Call tools/call with run_agent and an input string.`,
        })
      );
    }

    case "ping":
      return rpcHttpResponse(rpcResult(id, {}));

    case "tools/list":
      return rpcHttpResponse(rpcResult(id, { tools: [agentTool(agent)] }));

    case "tools/call": {
      const params = (rpc.params ?? {}) as { name?: unknown; arguments?: unknown };
      if (params.name !== "run_agent") {
        return rpcHttpResponse(rpcError(id, RPC.invalidParams, `Unknown tool: ${String(params.name)}`));
      }
      const args = (params.arguments ?? {}) as { input?: unknown };
      const input = String(args.input ?? "").trim().slice(0, inputLimit(slug));
      if (!input) {
        return rpcHttpResponse(rpcError(id, RPC.invalidParams, "input is required"));
      }

      const gated = checkWrappedSpendCap(agent, input, key);
      if (gated) return gated;

      try {
        const { output } = await performWrappedRun(agent, input, key);
        return rpcHttpResponse(
          rpcResult(id, { content: [{ type: "text", text: output }], isError: false })
        );
      } catch (error) {
        const message = error instanceof Error ? error.message : "run_failed";
        return rpcHttpResponse(
          rpcResult(id, {
            content: [{ type: "text", text: `Run failed: ${message}` }],
            isError: true,
          })
        );
      }
    }

    default:
      if (rpc.method.startsWith("notifications/")) return new Response(null, { status: 202 });
      return rpcHttpResponse(rpcError(id, RPC.methodNotFound, `Method not found: ${rpc.method}`));
  }
}
