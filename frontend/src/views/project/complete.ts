import { computed, type MaybeRefOrGetter, toValue } from 'vue';

import type { Project, ProjectFile } from '@/api/client';
import { useMeasures } from '@/i18n/format';

import { currentOf } from './files';

/** How many prints of a file make one object, or how many objects one print makes. */
export type Share = Pick<ProjectFile, 'quantity' | 'yields'>;

/** How many objects the plates of a file hold, when it says it. A G-code tells their outlines, and no names. */
export const objectsOf = (file: ProjectFile): number =>
  (currentOf(file)?.details?.plates ?? []).reduce((sum, { objects, pieces }) => sum + (pieces.length || objects.length), 0);

/** Whether there are several lines to add up. */
export const isSum = ({ hardware, complete }: Project): boolean => hardware.length > 0 || complete.files.length > 1;

/** Whether an object is something else than a single print, which says all of it already. */
export const addsUp = (project: Project): boolean =>
  isSum(project) ||
  project.complete.files.some((one) =>
    project.files.some(({ id, quantity, yields }) => id === one.file_id && (quantity > 1 || yields > 1)),
  );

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
