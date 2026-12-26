import { useI18n } from 'vue-i18n';

const UNITS = ['byte', 'kilobyte', 'megabyte', 'gigabyte', 'terabyte'] as const;

/**
 * A line never ends between a number and its unit, nor in the middle of a duration. The thin space that
 * browsers write before some units is as wide as the others.
 */
const whole = (text: string) => text.replace(/[ \u202f]/g, '\u00a0');

/** Sizes of files, as file explorers show them: "1.2 MB", "1,2 Mo". */
export function useSizes() {
  const { locale } = useI18n();
  return (bytes: number): string => {
    const step = Math.min(UNITS.length - 1, Math.floor(Math.log10(Math.max(1, bytes)) / 3));
    const written = new Intl.NumberFormat(locale.value, {
      style: 'unit',
      unit: UNITS[step],
      maximumFractionDigits: step > 1 ? 1 : 0,
    }).format(bytes / 1000 ** step);
    return whole(written);
  };
}

/** Lengths, volumes, weights and durations. */
export function useMeasures() {
  const { locale, t } = useI18n();
  const write = (value: number, digits = 1, least = 0) =>
    new Intl.NumberFormat(locale.value, {
      minimumFractionDigits: least,
      maximumFractionDigits: digits,
    }).format(value);
  return {
    /** "72 x 44 x 64 mm" */
    size: ({ x, y, z }: { x: number; y: number; z: number }) =>
      [write(x), write(y), whole(t('units.mm', { value: write(z) }))].join(' x '),
    millimetres: (value: number) => whole(t('units.mm', { value: write(value, 2) })),
    /** From mm3, as people count. */
    volume: (mm3: number) => whole(t('units.cm3', { value: write(mm3 / 1000, 1, 1) })),
    grams: (value: number) => whole(t('units.g', { value: write(value, value < 10 ? 1 : 0) })),
    /** Of filament at hand: "345 g", "1.2 kg". */
    weight: (value: number) =>
      whole(Math.round(value) < 1000 ? t('units.g', { value: write(value, 0) }) : t('units.kg', { value: write(value / 1000) })),
    money: (value: number, currency: string) =>
      new Intl.NumberFormat(locale.value, { style: 'currency', currency }).format(value),
    /** The same, while nobody knows the currency yet. */
    amount: (value: number) => write(value, 2, 2),
    /** The price of one unit: a kWh costs 0.1985. */
    rate: (value: number, currency: string) =>
      new Intl.NumberFormat(locale.value, { style: 'currency', currency, maximumFractionDigits: 4 }).format(value),
    /** What one costs when a hundred are bought at once: 0.035, which cents alone would call 0.04. */
    each: (value: number, currency: string) =>
      new Intl.NumberFormat(locale.value, {
        style: 'currency',
        currency,
        ...(value > 0 && value < 0.1 && { maximumFractionDigits: value < 0.01 ? 4 : 3 }),
      }).format(value),
    /** What something was bought for, without cents that nobody typed: "1000 €". */
    price: (value: number, currency: string) =>
      new Intl.NumberFormat(locale.value, { style: 'currency', currency, trailingZeroDisplay: 'stripIfInteger' }).format(value),
    /** "12 min and 0.9 g" */
    together: (values: string[]) => new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(values),
    hours: (value: number) => whole(t('units.h', { value: write(value, 0) })),
    celsius: (value: number) => whole(t('units.celsius', { value: write(value, 0) })),
    /** Of an angle. */
    degrees: (value: number) => t('units.degrees', { value: write(value, 0) }),
    speed: (value: number) => whole(t('units.mm_s', { value: write(value) })),
    /** From 0 to 100. */
    percent: (value: number) =>
      new Intl.NumberFormat(locale.value, { style: 'percent', maximumFractionDigits: 1 }).format(value / 100),
    duration: (seconds: number) => {
      const minutes = Math.max(1, Math.round(seconds / 60));
      const hours = Math.floor(minutes / 60);
      if (!hours) return whole(t('units.minutes', { minutes }));
      return whole(t('units.hours', { hours, minutes: String(minutes % 60).padStart(2, '0') }));
    },
  };
}

/** Dates in the language of the interface and the time zone of the browser. */
export function useDates() {
  const { t, locale } = useI18n();
  const format = (value: string, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale.value, options).format(new Date(value));
  /** Two dates in as few words as possible, with a word where browsers put a dash. */
  const between = (from: string, to: string, options: Intl.DateTimeFormatOptions, word: string) => {
    const parts = new Intl.DateTimeFormat(locale.value, options).formatRangeToParts(new Date(from), new Date(to));
    if (parts.every(({ source }) => source === 'shared')) return { one: true, said: parts.map(({ value }) => value).join('') };
    const said = parts.map(({ source, type, value }) =>
      source === 'shared' && type === 'literal' && /[-\u2010-\u2015]/.test(value) ? ` ${word} ` : value,
    );
    return { one: false, said: said.join('') };
  };
  return {
    /** A day without an hour is the same day everywhere. */
    day: (value: string) => format(value, { dateStyle: 'medium', ...(value.length === 10 && { timeZone: 'UTC' }) }),
    /** "19 to 23 Dec", with a word where browsers put a dash. */
    days: (from: string, to: string) => {
      const { one, said } = between(from, to, { day: 'numeric', month: 'short' }, t('units.until'));
      return one ? said : t('units.days', { days: said });
    },
    /** "January to December 2026" */
    months: (from: string, to: string) =>
      between(from, to, { month: 'long', year: 'numeric' }, t('units.until_month')).said,
    /** "December 2026" */
    month: (value: string) => format(value, { month: 'long', year: 'numeric' }),
    /** The same, of these last months. */
    monthLong: (value: string) => format(value, { month: 'long' }),
    /** Under a drawing: "Dec" */
    monthName: (value: string) => format(value, { month: 'short' }),
    year: (value: string) => format(value, { year: 'numeric' }),
    moment: (value: string) => format(value, { dateStyle: 'medium', timeStyle: 'short' }),
    /** To the second, for what follows closely. */
    instant: (value: string) => format(value, { dateStyle: 'short', timeStyle: 'medium' }),
  };
}
