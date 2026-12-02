import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// `npm run dev` serves the UI on :5173 and forwards /api to the Python engine on :8050
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8050' } },
  build: { outDir: 'dist', chunkSizeWarningLimit: 1500 },
})
