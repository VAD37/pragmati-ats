import { defineConfig } from '@playwright/test';

// The test runner uses one seeded tenant stack per invocation.
export default defineConfig({
  testDir: './tests',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  reporter: [['list']],
  outputDir: './out/_pw',
  use: {
    baseURL: process.env.E2E_BASE_URL,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 15_000,
    ignoreHTTPSErrors: true,
  },
});
