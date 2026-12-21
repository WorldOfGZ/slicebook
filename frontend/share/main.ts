import '@/styles/base.css';

import { createApp } from 'vue';

import { type LocaleFiles, setupI18n } from '@/i18n';

import ShareApp from './ShareApp.vue';

// Nothing is stored on a visitor's device: the language and theme follow their browser.
const { i18n } = await setupI18n(
  import.meta.glob('./locales/*.json') as LocaleFiles,
  navigator.languages,
);
createApp(ShareApp).use(i18n).mount('#app');
