import { computed, type MaybeRefOrGetter, toValue } from 'vue';

import type { Project } from '@/api/client';
import { useMeasures } from '@/i18n/format';

/** Whether there is something to add up: a single print says all of it already. */
export const addsUp = ({ files, hardware, complete }: Project): boolean =>
  hardware.length > 0 ||
  complete.files.length > 1 ||
  complete.files.some((one) => files.some(({ id, quantity }) => id === one.file_id && quantity > 1));

/** What the object takes with all its parts, as it is written on the page. */
export function useComplete(project: MaybeRefOrGetter<Project>) {
  const { duration, weight, money } = useMeasures();
  const complete = computed(() => toValue(project).complete);

  /** Nothing without an amount, nor while nothing says in which currency. */
  const price = (value?: number | null): string | undefined => {
    const { currency } = complete.value;
    return currency && value !== null && value !== undefined ? money(value, currency) : undefined;
  };
  const taking = (seconds: number, grams: number): string =>
    [seconds && duration(seconds), grams && weight(grams)].filter(Boolean).join(', ');
  const sum = (of: 'seconds' | 'grams') => complete.value.files.reduce((total, one) => total + one[of], 0);
  const all = computed(() => taking(sum('seconds'), sum('grams')));

  return { complete, price, taking, all };
}
