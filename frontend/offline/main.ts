import '@/styles/base.css';

import { createPinia } from 'pinia';
import { createApp, watch } from 'vue';

import AwayPage from '@/components/AwayPage.vue';
import { type LocaleFiles, setupI18n } from '@/i18n';
import { away, wait, watchReach } from '@/reach';
import { usePreferences } from '@/stores/preferences';

/**
 * The page that a browser shows when Slicebook does not answer at all: sw.js gives it in the place of the
 * one that was asked for, whose address stays. It knows nothing of the library.
 */
const app = createApp(AwayPage).use(createPinia());
const saved = usePreferences().locale;
const { i18n } = await setupI18n(
  import.meta.glob('../src/locales/*.json') as LocaleFiles,
  saved ? [saved, ...navigator.languages] : navigator.languages,
);
app.use(i18n).mount('#app');

away.value = true;
watchReach();
wait();
watch(away, (now) => {
  if (now) return;
  // Someone who opens this very page would only see it again.
  if (window.location.pathname === '/offline.html') window.location.replace('/');
  else window.location.reload();
});
