import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL(".", import.meta.url)), "");
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: {
      port: 5173,
      host: "0.0.0.0",
      // Same-origin API in development: the browser calls /api on the Vite
      // server, which forwards to Django. No CORS needed.
      proxy: {
        "/api": { target: env.DEV_API_PROXY_TARGET || "http://localhost:8000" },
      },
    },
  };
});
