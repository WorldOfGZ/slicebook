import '@/styles/base.css';

import { createApp } from 'vue';

import { watchParts } from '@/fresh';
import { type LocaleFiles, setupI18n } from '@/i18n';

import ShareApp from './ShareApp.vue';

// The page itself: all that a visitor may ask is under its address.
watchParts(window.location.pathname, () => window.location.href);
// Nothing is stored on a visitor's device: the language and theme follow their browser.
const { i18n } = await setupI18n(
  import.meta.glob('./locales/*.json') as LocaleFiles,
  navigator.languages,
);
createApp(ShareApp).use(i18n).mount('#app');
