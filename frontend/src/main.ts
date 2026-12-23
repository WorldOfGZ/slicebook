import '@/styles/base.css';

import { createPinia } from 'pinia';
import { createApp } from 'vue';

import App from './App.vue';
import { type LocaleFiles, setupI18n } from './i18n';
import { localesKey } from './i18n/locales';
import { tell, watchProblems } from './problems';
import { router } from './router';
import { usePreferences } from './stores/preferences';

const app = createApp(App).use(createPinia());
watchProblems(app, () => router.currentRoute.value.matched.at(-1)?.path ?? '');
// A page that cannot be loaded, because the server was updated since for example.
router.onError((problem) => tell(problem));
const saved = usePreferences().locale;
const { i18n, available, setLocale } = await setupI18n(
  import.meta.glob('./locales/*.json') as LocaleFiles,
  saved ? [saved, ...navigator.languages] : navigator.languages,
);
app.use(i18n).use(router).provide(localesKey, { available, setLocale }).mount('#app');
