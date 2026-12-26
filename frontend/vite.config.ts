import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    fs: { allow: [".", "../src/main/resources/branding"] },
    proxy: {
      "/v0": "http://localhost:8080",
      "/assets": "http://localhost:8080"
    }
  }
});
