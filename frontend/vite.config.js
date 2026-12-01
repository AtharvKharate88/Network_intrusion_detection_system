import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const apiTarget = (process.env.NIDS_API_PROXY_TARGET || env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
  return {
    plugins: [react()],
    base: command === "build" ? "./" : "/",
    server: {
      port: Number(env.VITE_PORT) || 5173,
      host: env.VITE_HOST || "127.0.0.1",
      proxy: {
        "/api": { target: apiTarget, changeOrigin: false },
      },
    },
  };
});
