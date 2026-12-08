import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发期把 /api 转到控制面，前端代码里不写后端地址
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8080', changeOrigin: true },
      // 产物里的定妆图等静态资源也由控制面出，前端不写死后端地址
      '/artifacts': { target: 'http://localhost:8080', changeOrigin: true },
    },
  },
})
