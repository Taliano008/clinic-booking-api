import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const api = ["/auth", "/doctors", "/appointments", "/patients", "/payments", "/chat", "/config"];

export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  server: { proxy: Object.fromEntries(api.map((path) => [path, "http://127.0.0.1:8000"])) },
});
