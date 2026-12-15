import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  base: '/fssp/',
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/fssp/api/': {
        target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000',
        rewrite: path => path.replace(/^\/fssp(?=\/api\/)/, ''),
      },
    },
  },
});
