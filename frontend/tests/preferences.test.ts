import { flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import PreferencesBar from '@/components/PreferencesBar.vue';
import { localesKey } from '@/i18n/locales';
import { usePreferences } from '@/stores/preferences';

beforeEach(() => setActivePinia(createPinia()));

describe('preferences store', () => {
  it('remembers the theme and applies it to the page', () => {
    usePreferences().setTheme('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    setActivePinia(createPinia());
    expect(usePreferences().theme).toBe('dark');
  });

  it('leaves no trace when the theme follows the system', () => {
    const preferences = usePreferences();
    preferences.setTheme('dark');
    preferences.setTheme('system');
    expect(document.documentElement.dataset.theme).toBeUndefined();
    expect(localStorage).toHaveLength(0);
  });

  it('colours the bars of a phone as the page', () => {
    for (const scheme of ['light', 'dark']) {
      const bar = document.createElement('meta');
      bar.name = 'theme-color';
      bar.dataset.scheme = scheme;
      bar.setAttribute('media', `(prefers-color-scheme: ${scheme})`);
      document.body.append(bar);
    }
    const bars = () => [...document.querySelectorAll('meta')].map((bar) => bar.getAttribute('media'));
    const system = bars();
    usePreferences().setTheme('dark');
    expect(bars()).toEqual(['not all', 'all']);
    usePreferences().setTheme('light');
    expect(bars()).toEqual(['all', 'not all']);
    usePreferences().setTheme('system');
    expect(bars()).toEqual(system);
  });

  it('ignores an unknown saved theme', () => {
    localStorage.setItem('slicebook.theme', 'neon');
    expect(usePreferences().theme).toBe('system');
  });

  it('works when the browser blocks storage', () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    const preferences = usePreferences();
    preferences.setTheme('light');
    expect(preferences.theme).toBe('light');
  });
});

describe('PreferencesBar', () => {
  it('changes the language and the theme', async () => {
    const setLocale = vi.fn(async () => undefined);
    const wrapper = mount(PreferencesBar, {
      global: { provide: { [localesKey as symbol]: { available: ['en', 'fr'], setLocale } } },
    });
    const [language, theme] = wrapper.findAll('select');
    expect(language?.findAll('option').map((option) => option.text())).toEqual([
      'English',
      'Français',
    ]);
    await language?.setValue('fr');
    await theme?.setValue('dark');
    await flushPromises();
    expect(setLocale).toHaveBeenCalledWith('fr');
    expect(localStorage.getItem('slicebook.locale')).toBe('fr');
    expect(document.documentElement.dataset.theme).toBe('dark');
  });
});
