import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: { baseURL: 'http://127.0.0.1:5173' },
  webServer: [
    {
      cwd: '../backend',
      command: process.platform === 'win32'
        ? '.venv\\Scripts\\python.exe -m uvicorn app.main:app --no-proxy-headers --no-access-log'
        : 'python -m uvicorn app.main:app --no-proxy-headers --no-access-log',
      url: 'http://127.0.0.1:8000/api/health',
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5173 --strictPort',
      url: 'http://127.0.0.1:5173',
    },
  ],
})
