import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import { defineComponent } from 'vue';

import { type LocaleFiles, localeName, pickLocale, setupI18n } from '@/i18n';
import { useMeasures, useSizes } from '@/i18n/format';

const files: LocaleFiles = {
  './locales/en.json': async () => ({ default: { a: { hello: 'Hello', only_en: 'Only' } } }),
  './locales/fr.json': async () => ({ default: { a: { hello: 'Bonjour', sure: 'Pour {who} : {n} %, vraiment ?' } } }),
};

describe('pickLocale', () => {
  it.each([
    [['fr'], 'fr'],
    [['fr-CA', 'en'], 'fr'],
    [['de', 'fr'], 'fr'],
    [['de'], 'en'],
    [[], 'en'],
  ])('picks a language for %j', (wanted, expected) => {
    expect(pickLocale(wanted, ['en', 'fr'])).toBe(expected);
  });
});

describe('localeName', () => {
  it('names each language in that language', () => {
    expect(localeName('en')).toBe('English');
    expect(localeName('fr')).toBe('Français');
  });
});

describe('numbers', () => {
  it('stay on the line of their unit', () => {
    let said: string[] = [];
    mount(defineComponent(() => {
      const { duration, grams, weight, hours, size, speed, volume } = useMeasures();
      said = [duration(9600), duration(300), grams(60), weight(1200), hours(5000), speed(200), volume(4300), useSizes()(18e6), size({ x: 72, y: 44, z: 64 })];
      return () => null;
    }));
    expect(said).toEqual([
      '2\u00a0h\u00a040\u00a0min', '5\u00a0min', '60\u00a0g', '1.2\u00a0kg', '5,000\u00a0h', '200\u00a0mm/s', '4.3\u00a0cm³', '18\u00a0MB',
      // Between two sides, a line may end.
      '72 x 44 x 64\u00a0mm',
    ]);
  });
});

describe('setupI18n', () => {
  it('finds the languages from the files and starts in the wanted one', async () => {
    const { i18n, available } = await setupI18n(files, ['fr-FR']);
    expect(available).toEqual(['en', 'fr']);
    expect(i18n.global.t('a.hello')).toBe('Bonjour');
    expect(document.documentElement.lang).toBe('fr');
  });

  it('falls back to the reference language for a missing key', async () => {
    const { i18n } = await setupI18n(files, ['fr']);
    expect(i18n.global.t('a.only_en')).toBe('Only');
  });

  it('never starts a line with a sign that French sets apart', async () => {
    const { i18n } = await setupI18n(files, ['fr']);
    expect(i18n.global.t('a.sure', { who: 'moi', n: 5 })).toBe('Pour moi\u00a0: 5\u00a0%, vraiment\u00a0?');
  });

  it('changes language on demand', async () => {
    const { i18n, setLocale } = await setupI18n(files, ['en']);
    await setLocale('fr');
    expect(i18n.global.t('a.hello')).toBe('Bonjour');
    expect(document.documentElement.lang).toBe('fr');
  });
});
