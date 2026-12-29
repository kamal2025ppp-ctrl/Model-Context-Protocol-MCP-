import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  timeout: 90000,
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:8765', headless: true, trace: 'retain-on-failure' },
  webServer: {
    command: process.platform === 'win32'
      ? 'powershell.exe -NoProfile -NonInteractive -File scripts/start-demo.ps1 -Directory data/demo-browser-ci -Port 8765'
      : 'python -m app.demo --directory data/demo-browser-ci --port 8765',
    cwd: '..',
    url: 'http://127.0.0.1:8765/api/v1/health',
    timeout: 240000,
    reuseExistingServer: false,
    env: { MCP_SENTINEL_DEMO_PASSWORD: 'browser-test-only-2026' }
  }
})
