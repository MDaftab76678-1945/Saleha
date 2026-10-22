import { defineConfig } from 'astro/config';
import react from '@astrojs/react';
import { fileURLToPath, URL } from 'node:url';

// The absolute origin the site is served from. Astro needs this to emit
// canonical URLs, the sitemap and robots.txt. Set PUBLIC_SITE_URL in the
// deployment environment; the repository is the fallback because it is the
// one URL that is known to exist rather than assumed.
const site = process.env.PUBLIC_SITE_URL || 'https://github.com/MDaftab76678-1945/Saleha';

// The @saleha/* workspace packages are consumed straight from their
// TypeScript sources rather than a built dist/, so Vite has to be told
// how to resolve them -- the same aliasing apps/desktop's vite.config.ts
// already does.
export default defineConfig({
  site,
  integrations: [react()],
  output: 'static',
  vite: {
    resolve: {
      alias: {
        '@saleha/core': fileURLToPath(new URL('../../packages/core/src/index.ts', import.meta.url)),
        '@saleha/ui': fileURLToPath(new URL('../../packages/ui/src/index.ts', import.meta.url)),
      },
    },
  },
});

