import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// The local server answers only at 127.0.0.1 or localhost on its own port, and only to its own page (Host and Origin
// are checked). In `npm run dev` the page comes from the Vite dev server, so the proxy says the server's own address:
// changeOrigin sets the Host to the target, and an Origin of the dev page itself is set to the target too. An Origin
// of any other site is passed on as it is, so the server still refuses it.
const SERVER = "http://127.0.0.1:8787";

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: SERVER,
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on("proxyReq", (proxyReq, req) => {
            const origin = req.headers.origin;
            if (origin && origin === `http://${req.headers.host}`) proxyReq.setHeader("origin", SERVER);
          });
        },
      },
    },
  },
  test: { include: ["src/**/*.test.ts"] },
});
