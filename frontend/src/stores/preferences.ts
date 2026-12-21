import { defineStore } from 'pinia';
import { ref } from 'vue';

export const THEMES = ['system', 'light', 'dark'] as const;
export type Theme = (typeof THEMES)[number];

const THEME_KEY = 'slicebook.theme';
const LOCALE_KEY = 'slicebook.locale';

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
  }

  function setLocale(value: string): void {
    locale.value = value;
    write(LOCALE_KEY, value);
  }

  return { theme, locale, setTheme, setLocale };
});
