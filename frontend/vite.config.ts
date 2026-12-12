import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      input: { console: "index.html", user: "user/index.html" },
      output: {
        manualChunks: (id) =>
          id.includes("/node_modules/recharts/") ? "charts" : undefined,
        onlyExplicitManualChunks: true,
      },
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:5050",
      "/socket.io": { target: "http://127.0.0.1:5050", ws: true },
    },
  },
});
