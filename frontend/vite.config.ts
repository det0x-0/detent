import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // "npm run dev" passes API calls on to the backend.
  server: { port: 5173, proxy: { '/api': { target: 'http://127.0.0.1:8020', changeOrigin: true } } },
  build: { chunkSizeWarningLimit: 1200 },
})
