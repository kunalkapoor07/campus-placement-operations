import { defineConfig, devices } from '@playwright/test'

const PORT = 8123
const chromium = {
  ...devices['Desktop Chrome'],
  // Lets a sandbox with a preinstalled browser skip the download.
  launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH || undefined },
}

export default defineConfig({
  testDir: './e2e',
  // Staff journeys change shared records, so they run after the read-only ones, in order.
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: 'retain-on-failure' },
  projects: [
    { name: 'phone', testMatch: /public|layout/, use: { ...chromium, viewport: { width: 390, height: 844 }, hasTouch: true } },
    { name: 'tablet', testMatch: /layout/, use: { ...chromium, viewport: { width: 768, height: 1024 } } },
    { name: 'desktop', testMatch: /public|layout/, use: { ...chromium, viewport: { width: 1440, height: 900 } } },
    {
      name: 'staff',
      testMatch: /staff/,
      dependencies: ['phone', 'tablet', 'desktop'],
      use: { ...chromium, viewport: { width: 1440, height: 900 } },
      workers: 1,
    },
  ],
  webServer: {
    command: 'uv run python -m tests.e2e_server',
    cwd: '../backend',
    env: { PORT: String(PORT) },
    url: `http://127.0.0.1:${PORT}/readyz`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
