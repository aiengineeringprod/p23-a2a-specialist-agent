import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API listens on 8000 inside Compose. Native runs point P23_API_URL at the local API.
const target = process.env.P23_API_URL || "http://127.0.0.1:8000";
const proxy = Object.fromEntries(
  ["/api", "/health", "/openapi.json", "/docs", "/metrics", "/a2a", "/.well-known"].map((path) => [path, target]),
);

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
});
