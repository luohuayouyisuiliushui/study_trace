import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5281,
    proxy: {
      "/api": "http://127.0.0.1:5280",
    },
  },
  test: {
    environment: "jsdom",
    clearMocks: true,
    globals: true,
    include: ["src/**/*.{test,spec}.{js,jsx}"],
  },
});
