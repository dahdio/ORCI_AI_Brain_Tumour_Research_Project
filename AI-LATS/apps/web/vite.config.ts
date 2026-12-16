import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/**
 * AI-LATS Vite Configuration (Phase 4 — Milestone 1)
 *
 * COOP/COEP evaluation note:
 * Global Cross-Origin-Opener-Policy / Cross-Origin-Embedder-Policy headers are
 * deliberately NOT forced globally here because they break third-party OAuth popups
 * and external font/resource loading unless every subresource ships CORP headers.
 * Our synchronized physical-coordinate 3-plane MPR engine + Cornerstone3D integration
 * operates cleanly without requiring SharedArrayBuffer, while keeping strict WebGL
 * and typed-array disposal on unmount to protect 16 GB Windows laptops.
 */
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    target: "es2022",
    sourcemap: true,
  },
});
