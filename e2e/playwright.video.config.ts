import { defineConfig } from '@playwright/test';

// Films Slicebook, in e2e/video/out: npm run video
export default defineConfig({
  testDir: './video',
  globalSetup: './screenshots/instance.ts',
  timeout: 1_200_000,
  expect: { timeout: 15_000 },
  workers: 1,
  reporter: [['list']],
  // The whole browser, which uses the graphics card.
  use: { channel: 'chromium', serviceWorkers: 'block', timezoneId: 'UTC' },
});
