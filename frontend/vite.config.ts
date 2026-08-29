import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base: "./" - build ma dzialac spod dowolnej sciezki, bo FastAPI montuje
// katalog dist/ jako pliki statyczne pod "/".
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
  server: {
    // Wylacznie dla `npm run dev` poza kontenerem. W obrazie frontend jest
    // serwowany z tego samego origin co API, wiec proxy nie jest uzywane.
    proxy: {
      "/api": {
        target: process.env.VITE_DEV_API_PROXY ?? "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
