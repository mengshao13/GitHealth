import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发期 /api 代理到 FastAPI（8000），避免 CORS 问题
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
