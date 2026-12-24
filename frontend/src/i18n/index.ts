import { nextTick } from 'vue';
import { createI18n } from 'vue-i18n';

const REFERENCE_LOCALE = 'en';

type Messages = Record<string, Record<string, string>>;
/** What `import.meta.glob('./locales/*.json')` returns: adding a language is adding a file. */
export type LocaleFiles = Record<string, () => Promise<{ default: Messages }>>;

function loadersByCode(files: LocaleFiles): Map<string, LocaleFiles[string]> {
  const code = (file: string) => file.replace(/^.*\/|\.json$/g, '');
  return new Map(Object.entries(files).map(([file, load]) => [code(file), load]));
}

/** The first wanted language that exists, "fr-CA" falling back to "fr". */
export function pickLocale(wanted: readonly string[], available: readonly string[]): string {
  for (const tag of wanted) {
    const match = [tag, tag.split('-')[0]].find((code) => code && available.includes(code));
    if (match) return match;
  }
  return REFERENCE_LOCALE;
}

/** French has a space before these signs, and a line must not start with one of them. */
const keepTogether = <T>(text: T) =>
  (typeof text === 'string' ? text.replace(/ (?=[:!?%])/g, '\u00a0') : text) as T;

/** The name of a language in that language: "English", "Français". */
export function localeName(code: string): string {
  const name = new Intl.DisplayNames([code], { type: 'language' }).of(code) ?? code;
  return name.charAt(0).toLocaleUpperCase(code) + name.slice(1);
}

export async function setupI18n(files: LocaleFiles, wanted: readonly string[]) {
  const loaders = loadersByCode(files);
  const available = [...loaders.keys()].sort();
  const i18n = createI18n({
    legacy: false,
    locale: REFERENCE_LOCALE,
    fallbackLocale: REFERENCE_LOCALE,
    postTranslation: keepTogether,
    messages: {} as Record<string, Messages>,
  });

  async function load(code: string): Promise<void> {
    if (i18n.global.availableLocales.includes(code)) return;
    const file = await loaders.get(code)?.();
    if (file) i18n.global.setLocaleMessage(code, file.default);
  }

  async function setLocale(code: string): Promise<void> {
    await load(code);
    i18n.global.locale.value = code;
    document.documentElement.lang = code;
    await nextTick();
  }

  await load(REFERENCE_LOCALE);
  await setLocale(pickLocale(wanted, available));
  return { i18n, available, setLocale };
}

export type I18nSetup = Awaited<ReturnType<typeof setupI18n>>;
