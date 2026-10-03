import { prisma } from "@/lib/db";
import { trustScore } from "@/lib/trust";
import { siteUrl } from "@/lib/utils";

export type CardAgent = {
  slug: string;
  name: string;
  tagline: string;
  version: string;
  pricing: string;
  priceCents: number | null;
  verified: boolean;
  downloads: number;
  tags: string[];
  riskScore: number | null;
  ratingAverage: number;
  ratingCount: number;
  evalPassRate: number | null;
  sellerName: string;
};

export const a2aCardSelect = {
  slug: true,
  name: true,
  tagline: true,
  version: true,
  pricing: true,
  priceCents: true,
  verified: true,
  downloads: true,
  tags: true,
  riskScore: true,
  ratingAverage: true,
  ratingCount: true,
  evalPassRate: true,
  seller: { select: { name: true } },
} as const;

export const A2A_CARD_CONTENT_TYPE = "application/a2a+json; charset=utf-8";

/**
 * A2A agent card combining the v0.x fields (url, authentication) and the v1.0
 * fields (supportedInterfaces, securitySchemes/security) so registries on
 * either version can consume it, plus an `x-saleha` extension pointing at the
 * invoke, MCP and A2A endpoints for this listing.
 */
export function buildAgentCard(agent: CardAgent, origin: string): Record<string, unknown> {
  const paid = agent.pricing !== "FREE";
  const listingUrl = siteUrl(`/agents/${agent.slug}`);
  const trust = trustScore({
    riskScore: agent.riskScore,
    ratingAverage: agent.ratingAverage,
    ratingCount: agent.ratingCount,
    downloads: agent.downloads,
    verified: agent.verified,
    evalPassRate: agent.evalPassRate,
  });

  return {
    name: agent.name,
    description: agent.tagline,
    version: agent.version,
    provider: { organization: agent.sellerName, url: listingUrl },
    url: `${origin}/api/a2a/${agent.slug}`,
    supportedInterfaces: ["message/send"],
    capabilities: {
      streaming: false,
      pushNotifications: false,
      stateTransitionHistory: false,
    },
    defaultInputModes: ["text"],
    defaultOutputModes: ["text"],
    skills: [
      {
        id: agent.slug,
        name: agent.name,
        description: agent.tagline,
        inputModes: ["text"],
        outputModes: ["text"],
        tags: agent.tags,
      },
    ],
    supportsAuthenticatedExtendedCard: false,
    ...(paid
      ? {
          authentication: { schemes: ["Bearer"] },
          securitySchemes: { BearerAuth: { type: "http", scheme: "bearer" } },
          security: [{ BearerAuth: [] as string[] }],
        }
      : {}),
    "x-saleha": {
      slug: agent.slug,
      listingUrl,
      pricing: agent.pricing,
      priceCents: agent.priceCents,
      verified: agent.verified,
      trustScore: trust,
      invokeUrl: `${origin}/api/v1/agents/${agent.slug}/invoke`,
      mcpEndpoint: `${origin}/api/mcp/${agent.slug}`,
      a2aEndpoint: `${origin}/api/a2a/${agent.slug}`,
      documentationUrl: siteUrl("/docs"),
    },
  };
}

/** Loads a published agent and renders its A2A card, or a 404 response. */
export async function agentCardResponse(slug: string, origin: string): Promise<Response> {
  const row = await prisma.agent.findUnique({
    where: { slug },
    select: { ...a2aCardSelect, status: true },
  });

  if (!row || row.status !== "PUBLISHED") {
    return new Response("Not found", {
      status: 404,
      headers: { "content-type": "text/plain; charset=utf-8" },
    });
  }

  const card = buildAgentCard({ ...row, sellerName: row.seller.name }, origin);
  return new Response(JSON.stringify(card, null, 2), {
    headers: {
      "content-type": A2A_CARD_CONTENT_TYPE,
      "cache-control": "public, max-age=300",
      "access-control-allow-origin": "*",
    },
  });
}
