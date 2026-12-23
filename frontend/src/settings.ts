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

export type Sent = Record<string, string | number | null>;

/** The numbers that a form sends. An empty one is zero, unless it means something by itself. */
export function numbers(fields: readonly SettingField[], values: Typed): Record<string, number | null> {
  const asked = fields.filter(({ kind }) => kind === 'number');
  return Object.fromEntries(
    asked.map(({ name, nullable }) => {
      const typed = (values[name] ?? '').trim();
      return [name, nullable && !typed ? null : Number(typed.replace(',', '.')) || 0];
    }),
  );
}

/** What a form sends. */
export function toSend(fields: readonly SettingField[], values: Typed): Sent {
  const settings: Sent = numbers(fields, values);
  for (const { name, kind, known } of fields) {
    if (kind === 'number') continue;
    const typed = (values[name] ?? '').trim();
    // Nothing typed over a secret: it stays.
    if (typed || kind !== 'secret' || !known) settings[name] = typed;
  }
  return settings;
}
