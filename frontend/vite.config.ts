import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import tailwind from '@tailwindcss/vite'

export default defineConfig({
  plugins: [vue(), tailwind()],
  optimizeDeps: {
    include: ['echarts/core', 'echarts/charts', 'echarts/components', 'echarts/renderers'],
  },
  server: {
    host: '127.0.0.1',
    strictPort: true,
    proxy: { '/api': process.env.SIGA_API_TARGET ?? 'http://127.0.0.1:8000' },
  },
  test: { environment: 'jsdom' },
})
