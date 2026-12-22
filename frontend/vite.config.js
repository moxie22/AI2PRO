import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// history 路由：构建产物由 Caddy 托管，非页面请求回退 index.html。
// base 固定根路径，对外地址与拆分前一致。
export default defineConfig({
  base: '/',
  plugins: [vue()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8100' }
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    assetsDir: 'assets',
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue', 'vue-router']
        }
      }
    }
  }
})
