import { computed, ref, shallowRef, watch } from 'vue';

import { useAction } from '@/api/action';
import { api, type FilamentUse, unwrap } from '@/api/client';

/** The last twelve months, a year such as "2026", or everything. */
export type Period = 'months' | 'all' | `${number}`;

const MONTHS = 12;
/** How many years the server adds up at once. A date that was typed wrong may be of any century. */
const YEARS = 120;
const firstYear = (first: Date, year: number) => Math.max(first.getFullYear(), year - YEARS + 1);

/** The first of each month where the reader lives, or of each year, and the end of the last one. */
export function momentsOf(period: Period, first: Date, now = new Date()): Date[] {
  const year = now.getFullYear();
  if (period === 'all') {
    const from = firstYear(first, year);
    return Array.from({ length: year - from + 2 }, (_, at) => new Date(from + at, 0, 1));
  }
  const [from, month] = period === 'months' ? [year, now.getMonth() - MONTHS + 1] : [Number(period), 0];
  return Array.from({ length: MONTHS + 1 }, (_, at) => new Date(from, month + at, 1));
}

/** Those that show something else than the last twelve months. */
export function periodsOf(first: string | null | undefined, now = new Date()): Period[] {
  if (!first) return ['months'];
  const year = now.getFullYear();
  const from = firstYear(new Date(first), year);
  const years = Array.from({ length: year - from + 1 }, (_, at): Period => `${year - at}`);
  // In December, the last twelve months are those of the year.
  const others = years.filter((one) => now.getMonth() < MONTHS - 1 || one !== `${year}`);
  return ['months', ...others, ...(years.length > 1 ? (['all'] as const) : [])];
}

const monthOf = (date: Date) => date.getFullYear() * 12 + date.getMonth();

/** How many months a use is spread over: not those before the first print, nor those to come. */
export function monthsOf(use: FilamentUse, end: Date, now = new Date()): number {
  const start = new Date(use.steps[0]?.start ?? now);
  const from = Math.max(monthOf(start), monthOf(new Date(use.first ?? start)));
  // The end is the first of the month that follows.
  return Math.max(1, Math.min(monthOf(end) - 1, monthOf(now)) - from + 1);
}

/** What was used, with the period that it is about: another one may already be chosen in the list. */
export interface Answer {
  use: FilamentUse;
  period: Period;
  /** When this period ends. */
  end: Date;
}

/** What the prints of a period used, once someone looks at it. */
export function useFilamentUse(wanted: () => boolean, spool?: () => string) {
  const { busy, error, run } = useAction();
  const period = ref<Period>('months');
  const answer = shallowRef<Answer>();
  const first = computed(() => answer.value?.use.first);

  async function load(): Promise<void> {
    if (!wanted()) return;
    const [asked, of] = [period.value, spool?.()];
    const moments = momentsOf(asked, new Date(first.value ?? Date.now()));
    const query = { between: moments.map((one) => one.toISOString()), spool: of };
    await run(async () => {
      const use = await unwrap(api.GET('/api/v1/prints/filament', { params: { query } }));
      // Someone may have chosen another one meanwhile.
      if (asked === period.value && of === spool?.()) answer.value = { use, period: asked, end: moments.at(-1) ?? new Date() };
    });
  }
  watch([wanted, period, () => spool?.()], load, { immediate: true });
  return { answer, busy, error, load, period, periods: computed(() => periodsOf(first.value)) };
}
