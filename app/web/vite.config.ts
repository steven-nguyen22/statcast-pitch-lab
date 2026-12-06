import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The UI calls /api/*; in development Vite forwards those to the FastAPI
// server (uvicorn api:app --app-dir app --port 8000).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});
