import { defineConfig } from '@playwright/test';

// Makes the pictures of the documentation again, in docs/images: npm run screenshots
export default defineConfig({
  testDir: './screenshots',
  globalSetup: './screenshots/instance.ts',
  timeout: 600_000,
  workers: 1,
  reporter: [['list']],
  use: { locale: 'en-US', timezoneId: 'UTC', viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 },
});
