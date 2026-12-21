import '@/styles/base.css';

import { createPinia } from 'pinia';
import { createApp } from 'vue';

import App from './App.vue';
import { type LocaleFiles, setupI18n } from './i18n';
import { localesKey } from './i18n/locales';
import { router } from './router';
import { usePreferences } from './stores/preferences';

const app = createApp(App).use(createPinia());
const saved = usePreferences().locale;
const { i18n, available, setLocale } = await setupI18n(
  import.meta.glob('./locales/*.json') as LocaleFiles,
  saved ? [saved, ...navigator.languages] : navigator.languages,
);
app.use(i18n).use(router).provide(localesKey, { available, setLocale }).mount('#app');
