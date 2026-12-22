import type { SettingField } from '@/api/client';

/** Texts that an integration brings, by language. */
export type Texts = Record<string, Record<string, string>>;

/** One of them, in the language of the interface or else in the reference one. */
export const textOf = (texts: Texts, locale: string, key: string): string =>
  texts[locale]?.[key] ?? texts.en?.[key] ?? '';

export type Typed = Record<string, string>;

/** What a form starts with. */
export const saved = (fields: readonly SettingField[]): Typed =>
  Object.fromEntries(fields.map(({ name, value }) => [name, String(value ?? '')]));

/** What a form sends. */
export function toSend(fields: readonly SettingField[], values: Typed): Record<string, string | number> {
  const settings: Record<string, string | number> = {};
  for (const { name, kind, known } of fields) {
    const typed = (values[name] ?? '').trim();
    if (kind === 'number') settings[name] = Number(typed.replace(',', '.')) || 0;
    // Nothing typed over a secret: it stays.
    else if (typed || kind !== 'secret' || !known) settings[name] = typed;
  }
  return settings;
}
