import type { InjectionKey } from 'vue';

import type { I18nSetup } from '.';

/** The installed languages and the way to change, provided by main.ts. */
export const localesKey: InjectionKey<Pick<I18nSetup, 'available' | 'setLocale'>> =
  Symbol('locales');
