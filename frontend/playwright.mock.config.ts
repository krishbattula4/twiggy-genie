import { defineConfig } from '@playwright/test'

// Only intercepted API responses are used. This suite needs no database or backend.
export default defineConfig({
  testDir: './tests',
  testMatch: 'production-ui.spec.ts',
  use: {
    baseURL: 'http://127.0.0.1:5173',
    ...(process.env.PLAYWRIGHT_CHROMIUM_PATH && {
      launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH },
    }),
  },
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1 --port 5173 --strictPort',
    url: 'http://127.0.0.1:5173',
  },
})
