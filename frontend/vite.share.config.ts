import { fileURLToPath } from 'node:url';

import vue from '@vitejs/plugin-vue';
import { defineConfig } from 'vite';

// The public share page. Everything it loads must live under "/s/", so that a proxy can open
// that prefix alone (docs/adr/0008). A shared build would put common code in "/assets/".
export default defineConfig({
  root: fileURLToPath(new URL('./share', import.meta.url)),
  base: '/s/',
  publicDir: false,
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: fileURLToPath(new URL('./dist/share', import.meta.url)),
    emptyOutDir: true,
  },
});
