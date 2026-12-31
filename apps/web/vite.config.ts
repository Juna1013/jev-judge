import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // API が許可しているのは 5173 番だけなので、使用中なら別の番号に逃げずに止める
  server: { port: 5173, strictPort: true },
});
