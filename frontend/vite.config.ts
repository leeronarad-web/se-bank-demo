import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, /api is proxied to the Istio ingress (kubectl port-forward) or to
// a local gateway. Set API_PROXY to change the target.
const target = process.env.API_PROXY ?? "http://localhost:8080";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true, proxy: { "/api": { target, changeOrigin: true } } },
  preview: { port: 5173, strictPort: true, proxy: { "/api": { target, changeOrigin: true } } },
});
