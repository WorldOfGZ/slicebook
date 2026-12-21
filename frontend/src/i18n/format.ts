import { useI18n } from 'vue-i18n';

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
