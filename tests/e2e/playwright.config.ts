import { defineConfig } from '@playwright/test';

// One walk per tenant. Steps retry inside the walk (lib/walk.ts), never at test level,
// because a worker restart would lose the shared page state.
export default defineConfig({
  testDir: './tests',
  timeout: 15 * 60_000,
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
