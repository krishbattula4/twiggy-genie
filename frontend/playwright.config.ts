import { defineConfig } from '@playwright/test'

// Separate ports let independent suites run side by side, each on its own database.
const api = Number(process.env.TEST_API_PORT ?? 8000)
const web = Number(process.env.TEST_WEB_PORT ?? 5173)
const server = `-m uvicorn ${process.env.SIMULATOR_CLOCK_FILE ? 'clocked_api' : 'app.main'}:app --port ${api} --no-proxy-headers --no-access-log`

export default defineConfig({
  testDir: './tests',
  // The disposable API retains the real per-peer registration limiter.
  workers: 1,
  timeout: 60000,
  use: { baseURL: `http://127.0.0.1:${web}` },
  webServer: [
    {
      cwd: '../backend',
      command: process.platform === 'win32'
        ? `.venv\\Scripts\\python.exe ${server}`
        : `python ${server}`,
      url: `http://127.0.0.1:${api}/api/health`,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${web} --strictPort`,
      url: `http://127.0.0.1:${web}`,
    },
  ],
})
