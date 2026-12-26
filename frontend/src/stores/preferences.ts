import { defineStore } from 'pinia';
import { ref } from 'vue';

import { LABEL_FORMATS, type LabelFormat } from '@/label';

export const THEMES = ['system', 'light', 'dark'] as const;
export type Theme = (typeof THEMES)[number];

const THEME_KEY = 'slicebook.theme';
const LOCALE_KEY = 'slicebook.locale';
const SLICERS_KEY = 'slicebook.slicers';
const LABEL_KEY = 'slicebook.label';

// Storage can be blocked by the browser: preferences then last until the page is closed.
function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function write(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    // Nothing to do: see above.
  }
}

/** Display preferences of this browser. They are never sent to the server. */
export const usePreferences = defineStore('preferences', () => {
  const saved = read(THEME_KEY);
  const theme = ref<Theme>(THEMES.find((name) => name === saved) ?? 'system');
  const locale = ref(read(LOCALE_KEY));

  function setTheme(value: Theme): void {
    theme.value = value;
    write(THEME_KEY, value === 'system' ? null : value);
    // public/theme.js does the same before the first paint.
    if (value === 'system') delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = value;
    for (const bar of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
      const { scheme } = bar.dataset;
      const chosen = scheme === value ? 'all' : 'not all';
      bar.setAttribute('media', value === 'system' ? `(prefers-color-scheme: ${scheme})` : chosen);
    }
  }

  function setLocale(value: string): void {
    locale.value = value;
    write(LOCALE_KEY, value);
  }

  /** The slicers of this computer, the last used first. */
  const slicers = ref((read(SLICERS_KEY) ?? '').split(' ').filter(Boolean));

  function keepSlicers(ids: string[]): void {
    slicers.value = ids;
    write(SLICERS_KEY, ids.length ? ids.join(' ') : null);
  }
  function setSlicer(id: string, installed: boolean): void {
    const others = slicers.value.filter((one) => one !== id);
    keepSlicers(installed ? [...others, id] : others);
  }
  const preferSlicer = (id: string) => keepSlicers([id, ...slicers.value.filter((one) => one !== id)]);

  /** The labels of the printer of this computer. */
  const known = read(LABEL_KEY);
  const label = ref<LabelFormat>(LABEL_FORMATS.find((one) => one === known) ?? 'small');
  function setLabel(value: LabelFormat): void {
    label.value = value;
    write(LABEL_KEY, value);
  }

  return { theme, locale, slicers, label, setTheme, setLocale, setSlicer, preferSlicer, setLabel };
});
