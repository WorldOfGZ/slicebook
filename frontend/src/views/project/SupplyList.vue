<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import UiStatus from '@/components/UiStatus.vue';
import UiSwatch from '@/components/UiSwatch.vue';
import { useMeasures } from '@/i18n/format';
import { barOf } from '@/looks';

import type { Supply } from './again';

/** Each filament to print with: the spool that has it, and whether enough is left on it. */
defineProps<{
  supplies: Supply[];
  /** Whether the spools are known. Otherwise, only what it takes. */
  known: boolean;
  /** Something to know about some of them, in the same order. */
  notes?: readonly (string | undefined)[];
}>();
const { t } = useI18n();
const { grams, weight } = useMeasures();

/** Under this much, a purge or a part that is cut off takes the rest. */
const SPARE = 10;
const nameOf = ({ row, spool }: Supply) =>
  (spool ? [spool.name, spool.material] : [row.kept?.name, row.material]).filter(Boolean).join(', ');

/** As its spool looks, or else as the last print or the file says. */
const painted = ({ row, spool }: Supply) => {
  const { color, look } = spool?.color ? spool : row;
  return { color, look };
};

function verdict({ row, spool, missing }: Supply): { kind: 'success' | 'warning'; text: string } | undefined {
  if (!spool) return { kind: 'warning', text: t('reprint.no_spool') };
  if (missing) return { kind: 'warning', text: t('reprint.missing', { weight: grams(missing) }) };
  if (spool.left === null || !Number(row.grams)) return undefined;
  return spool.left - Number(row.grams) < SPARE
    ? { kind: 'warning', text: t('reprint.barely') }
    : { kind: 'success', text: t('reprint.enough') };
}

function told({ row, spool, instead }: Supply): string {
  const needed = Number(row.grams) && grams(Number(row.grams));
  const has = spool && spool.left !== null ? weight(spool.left) : '';
  const other = instead && [instead.name, instead.left !== null && weight(instead.left), instead.location].filter(Boolean).join(', ');
  return [
    needed && (has ? t('reprint.needs', { needed, left: has }) : t('reprint.needs_only', { needed })),
    spool?.location && `${spool.location}.`,
    other && t('reprint.instead', { spool: other }),
  ]
    .filter(Boolean)
    .join(' ');
}

/** What the print takes, then what stays, out of a whole spool. */
function gauge(row: Supply['row'], { left, full }: Spool): string[] | undefined {
  if (left === null || !full) return undefined;
  const taken = Math.min(Number(row.grams), left);
  return [taken, left - taken].map((part) => `${Math.min(100, (part / full) * 100)}%`);
}
</script>

<template>
  <ul>
    <li v-for="(one, index) in supplies" :key="index">
      <strong><UiSwatch v-bind="painted(one)" />{{ nameOf(one) }}</strong>
      <span v-if="one.spool && gauge(one.row, one.spool)" class="gauge" aria-hidden="true">
        <span :style="{ width: gauge(one.row, one.spool)?.[0] }" class="taken" />
        <span :style="{ width: gauge(one.row, one.spool)?.[1], background: barOf(one.spool) }" class="left" />
      </span>
      <UiStatus v-if="known && verdict(one)" :kind="verdict(one)?.kind">{{ verdict(one)?.text }}</UiStatus>
      <span class="muted">{{ told(one) }}</span>
      <span v-if="notes?.[index]">{{ notes[index] }}</span>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
}

strong {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  min-width: 0;
  font-weight: var(--weight-strong);
  overflow-wrap: anywhere;
}

.gauge {
  display: flex;
  gap: 2px;
  height: 0.5rem;
  margin-block: var(--space-1);
  overflow: hidden;
  border: 1px solid var(--line-control);
  border-radius: var(--radius-pill);
  background: var(--surface-page);
}

.taken {
  background: var(--text);
}

.left {
  background: var(--line-control);
}

.muted {
  font-size: var(--text-sm);
}
</style>
