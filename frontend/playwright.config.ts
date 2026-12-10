import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.E2E_BASE_URL || 'http://127.0.0.1:4200';

export default defineConfig({
  testDir: './e2e',
  // Starting four Chromium contexts against a freshly rebuilt local container
  // can take longer than Playwright's 30-second default. Individual locator
  // assertions remain short and web-first, so this only protects test setup
  // from a cold browser/cache, not a broken UI state.
  timeout: 90_000,
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium', use: devices['Desktop Chrome'] },
    { name: 'mobile-chromium', use: devices['Pixel 7'] },
  ],
  webServer: process.env.E2E_BASE_URL ? undefined : {
    command: 'npm run start -- --host 127.0.0.1 --port 4200',
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    // Angular's first dev-server compilation can exceed two minutes on a
    // constrained local runner. This only controls test-server startup; it
    // does not extend individual UI assertions or hide a runtime failure.
    timeout: 600_000,
  },
});
