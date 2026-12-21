import { useI18n } from 'vue-i18n';

const UNITS = ['byte', 'kilobyte', 'megabyte', 'gigabyte'] as const;

/** Sizes of files, as file explorers show them: "1.2 MB", "1,2 Mo". */
export function useSizes() {
  const { locale } = useI18n();
  return (bytes: number): string => {
    const step = Math.min(UNITS.length - 1, Math.floor(Math.log10(Math.max(1, bytes)) / 3));
    return new Intl.NumberFormat(locale.value, {
      style: 'unit',
      unit: UNITS[step],
      maximumFractionDigits: step > 1 ? 1 : 0,
    }).format(bytes / 1000 ** step);
  };
}

/** Dates in the language of the interface and the time zone of the browser. */
export function useDates() {
  const { locale } = useI18n();
  const format = (value: string, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale.value, options).format(new Date(value));
  return {
    day: (value: string) => format(value, { dateStyle: 'medium' }),
    moment: (value: string) => format(value, { dateStyle: 'medium', timeStyle: 'short' }),
  };
}
