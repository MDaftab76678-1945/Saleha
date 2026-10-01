import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";

// Aliases mirror the "paths" entries in tsconfig.json: the @saleha/* workspace
// packages are consumed straight from their TypeScript sources rather than a
// built dist/, so Vite has to resolve them the same way the type-checker does.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@saleha/core": fileURLToPath(new URL("../../packages/core/src/index.ts", import.meta.url)),
      "@saleha/ui": fileURLToPath(new URL("../../packages/ui/src/index.ts", import.meta.url)),
      // The Studio UI is shared with the web app; one copy, used by both.
      "@studio": fileURLToPath(new URL("../web/src/components/studio", import.meta.url)),
    },
    // The shared files live under apps/web; without this they would load
    // apps/web's own React next to this app's, and hooks would break.
    dedupe: ["react", "react-dom", "lucide-react"],
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  server: {
    port: 5173,
    strictPort: true,
    // src-tauri is Rust and build output, not frontend: watching it made Vite
    // crash with EBUSY on target/debug/saleha.exe while cargo was writing it,
    // which took `tauri dev` down with it.
    watch: { ignored: ["**/src-tauri/**"] },
  },
});
