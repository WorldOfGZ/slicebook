import { defineConfig, devices } from '@playwright/test';

// The tests drive a running container, built with the component gallery:
//
//   docker build -t slicebook:e2e --build-arg DEV_UI=1 .
//   docker run --rm -d --name slicebook-e2e -p 8021:8020 slicebook:e2e
//   npm test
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
  },
  projects: [
    // Installs the instance once, for the tests of both sizes.
    { name: 'install', testMatch: 'install.setup.ts', use: devices['Pixel 7'] },
    { name: 'phone', dependencies: ['install'], use: devices['Pixel 7'] },
    {
      name: 'computer',
      dependencies: ['install'],
      use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } },
    },
  ],
});
