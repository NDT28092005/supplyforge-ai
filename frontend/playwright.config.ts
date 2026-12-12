import { defineConfig, devices } from '@playwright/test';

const chromiumExecutable = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE;
const e2ePort = process.env.PLAYWRIGHT_PORT || '4201';
const baseUrl = `http://127.0.0.1:${e2ePort}`;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: baseUrl,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure'
  },
  webServer: {
    command: `npm start -- --host 127.0.0.1 --port ${e2ePort}`,
    url: baseUrl,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000
  },
  projects: [
    {
      name: 'desktop-chromium',
      use: {
        ...devices['Desktop Chrome'],
        ...(chromiumExecutable ? { launchOptions: { executablePath: chromiumExecutable } } : {})
      }
    },
    {
      name: 'mobile-chromium',
      use: {
        ...devices['Pixel 5'],
        ...(chromiumExecutable ? { launchOptions: { executablePath: chromiumExecutable } } : {})
      }
    }
  ]
});
