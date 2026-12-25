<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useMeasures } from '@/i18n/format';
import { swatchOf } from '@/looks';

import { blank, type Ended, type Row, servedFor } from './filament';

/** The filament of a print: how much, and from which spool. */
const props = defineProps<{
  spools: Spool[];
  /** When a printer says that it ended. */
  job?: Ended | undefined;
}>();
const rows = defineModel<Row[]>({ required: true });
const { t } = useI18n();
const { grams } = useMeasures();

const options = computed(() =>
  props.spools.map(({ id, name, material, left }) => ({
    value: id,
    label: [name, material, left !== null && t('spools.left', { weight: grams(left) })]
      .filter(Boolean)
      .join(', '),
  })),
);
const found = (id: string) => props.spools.find((one) => one.id === id);
const painted = (row: Row) => {
  const spool = found(row.spool);
  return spool?.color ? spool : row;
};
function optionsOf({ spool, kept, likely = [] }: Row) {
  const none = { value: '', label: t('spools.none') };
  // One that its manager does not have any more: a print keeps it.
  const gone = kept && !found(kept.id)
    ? [{ value: kept.id, label: t('spools.gone', { name: kept.name, source: kept.source ?? t('filament.manager') }) }]
    : [];
  // With a single one, chosen already, there is nothing to look for.
  if (!likely.some((id) => id !== spool)) return [none, ...options.value, ...gone];
  const first = likely.flatMap((id) => options.value.filter(({ value }) => value === id));
  const others = options.value.filter(({ value }) => !likely.includes(value));
  return [
    none,
    ...first.map((one) => ({ ...one, group: t('spools.likely') })),
    ...[...others, ...gone].map((one) => ({ ...one, group: t('spools.others') })),
  ];
}

/** Without a spool, what to look for. With one that was found, how: people correct it otherwise. */
function told({ material, loaded, spool, clue, likely }: Row): string | undefined {
  if (spool) return clue && t(`spools.from_${clue}`);
  if (!material) return undefined;
  const wanted = t(loaded ? 'spools.loaded' : 'spools.wanted', { material });
  return likely?.length ? `${wanted} ${t('spools.several')}` : wanted;
}

/** Said, not refused: people may know better than the numbers. */
function missing(row: Row): string | undefined {
  const spool = found(row.spool);
  // Used by this print: what is left is what it did not take.
  if (!spool || spool.left === null || servedFor(spool, props.job)) return undefined;
  return Number(row.grams) > spool.left ? t('spools.short', { weight: grams(spool.left) }) : undefined;
}

function change(index: number, more: Partial<Row>): void {
  rows.value = rows.value.map((row, i) => (i === index ? { ...row, ...more } : row));
}
</script>

<template>
  <fieldset>
    <legend class="visually-hidden">{{ t('spools.title') }}</legend>
    <!-- One line of names for every row: the fields below start together, whatever is said under them. -->
    <div class="names" aria-hidden="true">
      <span>{{ t('spools.title') }}</span>
      <span>{{ t('spools.grams') }}</span>
    </div>
    <div v-for="(row, index) in rows" :key="index" class="row">
      <span class="swatch" :style="{ background: swatchOf(painted(row)) }" />
      <div class="spool">
        <UiSelect
          :model-value="row.spool"
          :label="t('spools.spool', { number: index + 1 })"
          :options="optionsOf(row)"
          bare
          @update:model-value="change(index, { spool: $event, clue: undefined })"
        />
        <p v-if="told(row)" class="muted">{{ told(row) }}</p>
        <p v-if="missing(row)" class="short" role="status">{{ missing(row) }}</p>
      </div>
      <UiField
        :model-value="row.grams"
        :label="t('spools.grams')"
        bare
        type="number"
        inputmode="decimal"
        min="0"
        step="any"
        @update:model-value="change(index, { grams: $event })"
      />
    </div>
    <UiButton class="add" @click="rows = [...rows, blank()]">{{ t('spools.add') }}</UiButton>
  </fieldset>
</template>

<style scoped>
fieldset {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.names,
.row {
  display: grid;
  grid-template-columns: 1.25rem minmax(0, 1fr) 6rem;
  align-items: start;
  gap: var(--space-2);
}

.names {
  /* As close to the fields as any other label */
  margin-bottom: calc(var(--space-1) - var(--space-3));
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.names > :first-child {
  grid-column: 1 / 3;
}

.swatch {
  width: 1.25rem;
  height: 1.25rem;
  /* In the middle of the fields next to it */
  margin-top: calc((var(--touch) - 1.25rem) / 2);
  border: 1px solid var(--line-control);
  border-radius: 50%;
}

.spool {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
}

.muted,
.short {
  font-size: var(--text-sm);
}

.short {
  color: var(--warning);
}

.add {
  justify-self: start;
}
</style>
