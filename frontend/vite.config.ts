/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// El nombre RestoOS es provisional (A-15): el manifiesto lo toma de aquí.
export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'RestoOS',
        short_name: 'RestoOS',
        description: 'Gestión integral de restaurantes',
        lang: 'es',
        theme_color: '#006c49',
        background_color: '#f8f9ff',
        display: 'standalone',
        start_url: '/',
        icons: [{ src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
      },
      workbox: { navigateFallbackDenylist: [/^\/api\//] },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: process.env.VITE_API_TARGET ?? 'http://localhost:8000', changeOrigin: true },
      // Sin changeOrigin: el servidor comprueba que el origen del WebSocket coincida con el anfitrión.
      '/ws': { target: process.env.VITE_API_TARGET ?? 'http://localhost:8000', ws: true },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
