import { fileURLToPath } from 'node:url'

import react, { reactCompilerPreset } from '@vitejs/plugin-react'
import babel from '@rolldown/plugin-babel'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vitest/config'

// The address of the backend, as the Vite server reaches it. In Docker Compose, the
// backend is a different container, so compose.yaml sets the variable.
const backendUrl = process.env.BACKEND_URL || 'http://localhost:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), babel({ presets: [reactCompilerPreset()] }), tailwindcss()],
  // The `@/` import path points to the src folder. The TypeScript settings have the same path.
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    // The browser talks only to the Vite server, so the frontend and the backend are one
    // site for it. The Vite server sends each request for /api to the backend. The
    // pattern does not match a path that only starts with the same letters, such as /apiary.
    proxy: {
      '^/api(/|$)': { target: backendUrl },
    },
  },
  // The unit tests run in jsdom with the same plugins as the app.
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', 'vite.config.test.ts'],
  },
})
