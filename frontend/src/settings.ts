import type { SettingField } from '@/api/client';

/** Texts that an integration brings, by language. */
export type Texts = Record<string, Record<string, string>>;

/** One of them, in the language of the interface or else in the reference one. */
export const textOf = (texts: Texts, locale: string, key: string): string =>
  texts[locale]?.[key] ?? texts.en?.[key] ?? '';

export type Typed = Record<string, string>;

/** Where the price of a material is typed: a setting of this kind has one field for each of them. */
export const priceOf = (setting: string, material: string) => `${setting}/${material}`;

/** What a form starts with. */
export const saved = (fields: readonly SettingField[]): Typed =>
  Object.fromEntries(
    fields.flatMap(({ name, value }) =>
      value && typeof value === 'object'
        ? Object.entries(value).map(([material, price]) => [priceOf(name, material), String(price)])
        : [[name, String(value ?? '')]],
    ),
  );

export type Sent = Record<string, string | number | null>;

const numberOf = (typed: string) => Number(typed.replace(',', '.')) || 0;

/** The numbers that a form sends. An empty one is zero, unless it means something by itself. */
export function numbers(fields: readonly SettingField[], values: Typed): Record<string, number | null> {
  const asked = fields.filter(({ kind }) => kind === 'number');
  return Object.fromEntries(
    asked.map(({ name, nullable }) => {
      const typed = (values[name] ?? '').trim();
      return [name, nullable && !typed ? null : numberOf(typed)];
    }),
  );
}

/** The prices of the materials, by setting. An empty one goes back to the usual price. */
export function materials(fields: readonly SettingField[], values: Typed): Record<string, Record<string, number | null>> {
  const asked = fields.filter(({ kind }) => kind === 'materials');
  return Object.fromEntries(
    asked.map(({ name }) => {
      const start = priceOf(name, '');
      const prices = Object.entries(values).filter(([key]) => key.startsWith(start));
      return [
        name,
        Object.fromEntries(
          prices.map(([key, value]) => [key.slice(start.length), value.trim() ? numberOf(value.trim()) : null]),
        ),
      ];
    }),
  );
}

/** What a form sends, but for the prices of materials. */
export function toSend(fields: readonly SettingField[], values: Typed): Sent {
  const settings: Sent = numbers(fields, values);
  for (const { name, kind, known } of fields) {
    if (kind === 'number' || kind === 'materials') continue;
    const typed = (values[name] ?? '').trim();
    // Nothing typed over a secret: it stays.
    if (typed || kind !== 'secret' || !known) settings[name] = typed;
  }
  return settings;
}
