import { NextRequest } from "next/server";
import { prisma } from "@/lib/db";
import { siteUrl } from "@/lib/utils";

export const dynamic = "force-dynamic";

function priceLabel(pricing: string, priceCents: number | null): string | null {
  if (pricing === "FREE") return "0";
  if (priceCents === null) return null;
  return (priceCents / 100).toFixed(2);
}

export async function GET(
  _request: NextRequest,
  ctx: { params: Promise<{ slug: string }> }
) {
  const { slug } = await ctx.params;
  const agent = await prisma.agent.findUnique({
    where: { slug },
    select: {
      slug: true,
      name: true,
      tagline: true,
      status: true,
      pricing: true,
      priceCents: true,
    },
  });

  const notFound = new Response("/* saleha: agent not found */\n", {
    status: 404,
    headers: { "content-type": "text/javascript; charset=utf-8" },
  });
  if (!agent || agent.status !== "PUBLISHED") return notFound;

  const url = siteUrl(`/agents/${agent.slug}`);
  const price = priceLabel(agent.pricing, agent.priceCents);
  const jsonld = {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: agent.name,
    description: agent.tagline,
    url,
    applicationCategory: "BusinessApplication",
    operatingSystem: "Any",
    ...(agent.pricing === "FREE"
      ? { isAccessibleForFree: true }
      : price !== null
        ? { offers: { "@type": "Offer", price, priceCurrency: "USD" } }
        : {}),
  };

  const meta = JSON.stringify({
    slug: agent.slug,
    name: agent.name,
    url,
    jsonld,
  });

  const script = `(function () {
  var script = document.currentScript;
  if (!script) return;
  var match = /\\/embed\\/([^\\/]+)\\/button\\.js/.exec(script.src || "");
  if (!match) return;
  var meta = ${meta};
  if (match[1] !== meta.slug) return;
  if (!window.__salehaJsonLd) {
    try {
      var ld = document.createElement("script");
      ld.type = "application/ld+json";
      ld.textContent = JSON.stringify(meta.jsonld);
      document.head.appendChild(ld);
      window.__salehaJsonLd = true;
    } catch (e) {}
  }
  var markers = document.querySelectorAll("[data-saleha-button]");
  for (var i = 0; i < markers.length; i++) {
    var marker = markers[i];
    var wanted = marker.getAttribute("data-saleha-button");
    if (wanted && wanted !== meta.slug) continue;
    if (marker.querySelector("a[data-saleha-embed]")) continue;
    var link = document.createElement("a");
    link.href = meta.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.setAttribute("data-saleha-embed", meta.slug);
    link.textContent = marker.getAttribute("data-saleha-label") || "View on Saleha";
    link.style.cssText =
      "display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:999px;border:1px solid #c7d2fe;background:#eef2ff;color:#3730a3;font:600 13px/1.2 system-ui,-apple-system,sans-serif;text-decoration:none;cursor:pointer";
    link.addEventListener("mouseenter", function () {
      this.style.background = "#e0e7ff";
    });
    link.addEventListener("mouseleave", function () {
      this.style.background = "#eef2ff";
    });
    marker.appendChild(link);
  }
})();
`;

  return new Response(script, {
    headers: {
      "content-type": "text/javascript; charset=utf-8",
      "cache-control": "public, max-age=300",
      "access-control-allow-origin": "*",
    },
  });
}
