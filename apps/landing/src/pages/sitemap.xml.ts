import type { APIRoute } from "astro";

// Hand-written sitemap rather than @astrojs/sitemap: this is a three-page
// static site, and avoiding the dependency keeps `astro build` runnable
// offline. Astro injects `site` from astro.config.mjs, so the origin here and
// the canonical URL on each page can never drift apart.
const LAST_MODIFIED = new Date().toISOString().slice(0, 10);

const PAGES: { path: string; priority: string; changefreq: string }[] = [
  { path: "/", priority: "1.0", changefreq: "weekly" },
  { path: "/compare/", priority: "0.9", changefreq: "monthly" },
  { path: "/privacy/", priority: "0.7", changefreq: "monthly" },
];

export const GET: APIRoute = ({ site }) => {
  const origin = (site?.toString() ?? "").replace(/\/+$/, "");

  // Without a configured site we cannot emit absolute URLs, and a relative
  // sitemap is invalid. Say so in the output instead of emitting a file that
  // silently fails to index.
  if (!origin) {
    return new Response(
      '<?xml version="1.0" encoding="UTF-8"?>\n' +
        '<!-- Invalid: no site origin configured. Set PUBLIC_SITE_URL. -->\n',
      { headers: { "Content-Type": "application/xml; charset=utf-8" } },
    );
  }

  const urls = PAGES.map(
    (page) =>
      `  <url>\n` +
      `    <loc>${origin}${page.path}</loc>\n` +
      `    <lastmod>${LAST_MODIFIED}</lastmod>\n` +
      `    <changefreq>${page.changefreq}</changefreq>\n` +
      `    <priority>${page.priority}</priority>\n` +
      `  </url>`,
  ).join("\n");

  const body =
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    `${urls}\n` +
    "</urlset>\n";

  return new Response(body, {
    headers: { "Content-Type": "application/xml; charset=utf-8" },
  });
};