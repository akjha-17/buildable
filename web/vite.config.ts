import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const CLOUD_API = "https://siting-api-448879139123.asia-south1.run.app";

// The app always calls /api on its own origin. Deployed, Firebase Hosting
// forwards /api/** to the Cloud Run service (D20); here the dev server forwards
// it: to the API on this machine (npm run dev), or to the deployed API
// (npm run dev:cloud). Same paths, no CORS, in all three places.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true, // the Maps key allows localhost:5173 only
    proxy: {
      "/api": mode === "cloud" ? { target: CLOUD_API, changeOrigin: true } : "http://127.0.0.1:8080",
    },
  },
}));
