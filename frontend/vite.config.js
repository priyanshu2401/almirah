import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, API and media requests are forwarded to Django on port 8000,
// so the frontend can call "/api/..." without CORS setup.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/media": "http://localhost:8000",
    },
  },
});
