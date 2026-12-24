import { describe, expect, it } from 'vitest';

import { type LocaleFiles, localeName, pickLocale, setupI18n } from '@/i18n';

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
