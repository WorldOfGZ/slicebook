import { defineConfig } from '@playwright/test';

// Makes the pictures of the documentation again, in docs/images: npm run screenshots
export default defineConfig({
  testDir: './screenshots',
  globalSetup: './screenshots/instance.ts',
  timeout: 600_000,
  // Without a graphics card, as on GitHub, comparing two versions takes far more than 5 seconds.
  expect: { timeout: 90_000 },
  workers: 1,
  reporter: [['list']],
  use: { serviceWorkers: 'block', locale: 'en-US', timezoneId: 'UTC', viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 },
});
