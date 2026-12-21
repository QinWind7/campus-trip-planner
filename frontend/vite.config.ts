import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发端口 5173，/api 代理到本机 FastAPI（127.0.0.1:8000）。
export default defineConfig({
  plugins: [vue()],
  server: {
    host: 'localhost',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
