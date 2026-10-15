import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The app always calls /api on its own origin. Deployed, Firebase Hosting
// forwards /api/** to the Cloud Run service (D20); here the dev server forwards
// it to the API running on this machine. Same paths, no CORS, in both places.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8080" },
  },
});
