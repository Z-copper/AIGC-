import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发期把 /api 转到控制面，前端代码里不写后端地址
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8080', changeOrigin: true },
    },
  },
})
