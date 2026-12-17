import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'node:path'

// Dev: `npm run dev` proxies /api to a locally running uvicorn (port 8001).
// Prod: nginx serves dist/ and proxies /api itself (see nginx.conf).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(__dirname, './src') },
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8001',
    },
  },
})
