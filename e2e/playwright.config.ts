import { defineConfig, devices } from '@playwright/test';

// The tests drive a running container, built with the component gallery:
//
//   docker build -t slicebook:e2e --build-arg DEV_UI=1 .
//   docker run --rm -d --name slicebook-e2e -p 8021:8020 slicebook:e2e
//   npm test
const AFTER = /(integrations|printers)\.spec\.ts/;

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : [['list']],
  use: {
    baseURL: process.env.BASE_URL ?? 'http://localhost:8021',
    locale: 'en-US',
    trace: 'on-first-retry',
    // Once it is there, tests cannot answer in the place of the server. offline.spec.ts has it.
    serviceWorkers: 'block',
  },
  projects: [
    // Installs the instance once, for all the tests.
    { name: 'install', testMatch: 'install.setup.ts', use: devices['Pixel 7'] },
    { name: 'phone', dependencies: ['install'], testIgnore: AFTER, use: devices['Pixel 7'] },
    // WebKit, the engine of every browser on an iPhone.
    { name: 'iphone', dependencies: ['install'], testIgnore: AFTER, use: devices['iPhone 15'] },
    {
      name: 'computer',
      dependencies: ['install'],
      testIgnore: AFTER,
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
    // Changes the whole instance: once the others are done.
    // One after the other, each with its own part of the settings.
    { name: 'integrations', dependencies: ['phone', 'iphone', 'computer'], testMatch: 'integrations.spec.ts', use: devices['Desktop Chrome'] },
    { name: 'printers', dependencies: ['integrations'], testMatch: 'printers.spec.ts', use: devices['Desktop Chrome'] },
  ],
});
