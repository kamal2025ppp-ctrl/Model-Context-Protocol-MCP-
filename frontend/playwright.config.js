import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: './tests',
  timeout: 90000,
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:8765', headless: true, trace: 'retain-on-failure' },
  webServer: {
    command: 'python -m app.demo --directory data/demo-browser-ci --port 8765',
    cwd: '..',
    url: 'http://127.0.0.1:8765/api/v1/health',
    timeout: 120000,
    reuseExistingServer: false,
    env: { MCP_SENTINEL_DEMO_PASSWORD: 'browser-test-only-2026' }
  }
})
