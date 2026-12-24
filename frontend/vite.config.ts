import { fileURLToPath } from 'node:url';

import vue from '@vitejs/plugin-vue';
import { defineConfig } from 'vitest/config';

const BACKEND = process.env.SLICEBOOK_BACKEND ?? 'http://127.0.0.1:8020';

// The interface, served at "/". The public share page is a separate build with its own
// configuration: vite.share.config.ts.
export default defineConfig(({ command }) => ({
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  define: {
    // The component gallery (/dev/ui) exists in development and in builds that ask for it.
    __DEV_UI__: JSON.stringify(command === 'serve' || process.env.SLICEBOOK_DEV_UI === '1'),
  },
  build: {
    outDir: 'dist/app',
    emptyOutDir: true,
    // The page that browsers keep for when nothing answers: scripts/build-sw.mjs lists what it is made of.
    rolldownOptions: { input: { index: 'index.html', offline: 'offline.html' } },
  },
  server: { port: 5180, strictPort: true, proxy: { '/api': BACKEND } },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.ts'],
    setupFiles: ['tests/setup.ts'],
    restoreMocks: true,
    // Style sheets are empty in tests, except the one whose contrasts are checked.
    css: { include: [/tokens\.css/] },
    coverage: {
      include: ['src/**/*.{ts,vue}', 'share/**/*.{ts,vue}'],
      exclude: ['src/main.ts', 'share/main.ts', 'src/api/schema.d.ts', 'src/views/dev/**',
        // It needs a graphics card, and the worker a browser: covered by e2e/.
        'src/three/stage.ts', 'src/three/reader.worker.ts'],
      reporter: ['text'],
      thresholds: { statements: 94, branches: 88, functions: 91, lines: 96 },
    },
  },
}));
