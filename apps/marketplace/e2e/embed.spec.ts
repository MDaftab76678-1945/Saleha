import { test, expect } from "@playwright/test";
import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

let slug = "";

test.beforeAll(async () => {
  const agent = await prisma.agent.findFirst({
    where: { status: "PUBLISHED" },
    orderBy: { createdAt: "asc" },
    select: { slug: true },
  });
  if (!agent) throw new Error("seed has no published agent");
  slug = agent.slug;
});

test.afterAll(async () => {
  await prisma.$disconnect();
});

test("serves an embeddable button script with JSON-LD metadata", async ({ request }) => {
  const res = await request.get(`/embed/${slug}/button.js`);
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("text/javascript");
  expect(res.headers()["access-control-allow-origin"]).toBe("*");
  const js = await res.text();
  expect(js).toContain(slug);
  expect(js).toContain("data-saleha-button");
  expect(js).toContain("SoftwareApplication");
  expect(js).toContain("data-saleha-embed");
});

test("unknown agent embed is a 404", async ({ request }) => {
  const res = await request.get("/embed/no-such-agent-xyz/button.js");
  expect(res.status()).toBe(404);
});

test("marker element renders a link and injected JSON-LD", async ({ page }) => {
  await page.goto("/");
  await page.evaluate(() => {
    const marker = document.createElement("div");
    marker.setAttribute("data-saleha-button", "");
    marker.id = "wl-marker";
    document.body.appendChild(marker);
  });
  await page.addScriptTag({ url: `/embed/${slug}/button.js` });

  const link = page.locator('#wl-marker a[data-saleha-embed]');
  await expect(link).toBeVisible();
  await expect(link).toHaveAttribute("href", new RegExp(`/agents/${slug}$`));
  await expect(link).toContainText("View on Saleha");

  const hasJsonLd = await page.evaluate((agentSlug) => {
    return Array.from(document.querySelectorAll('script[type="application/ld+json"]')).some(
      (node) => (node.textContent ?? "").includes(agentSlug)
    );
  }, slug);
  expect(hasJsonLd).toBe(true);
});
