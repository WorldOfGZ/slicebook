<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useMeasures } from '@/i18n/format';

import { blank, type Row } from './filament';

/** The filament of a print: how much, and from which spool. */
const props = defineProps<{ spools: Spool[] }>();
const rows = defineModel<Row[]>({ required: true });
const { t } = useI18n();
const { grams } = useMeasures();

const options = computed(() => [
  { value: '', label: t('spools.none') },
  ...props.spools.map(({ id, name, material, left }) => ({
    value: id,
    label: [name, material, left !== null && t('spools.left', { weight: grams(left) })]
      .filter(Boolean)
      .join(', '),
  })),
]);
const found = (id: string) => props.spools.find((one) => one.id === id);
/** One that is not at hand any more: a print keeps it. */
const optionsOf = ({ spool }: Row) =>
  !spool || found(spool) ? options.value : [...options.value, { value: spool, label: t('spools.gone', { id: spool }) }];

/** Said, not refused: people may know better than the numbers. */
function missing(row: Row): string | undefined {
  const left = found(row.spool)?.left;
  if (left === undefined || left === null || Number(row.grams) <= left) return undefined;
  return t('spools.short', { weight: grams(left) });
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
      <span class="swatch" :style="{ background: (found(row.spool)?.color ?? row.color) || 'none' }" />
      <div class="spool">
        <UiSelect
          :model-value="row.spool"
          :label="t('spools.spool', { number: index + 1 })"
          :options="optionsOf(row)"
          bare
          @update:model-value="change(index, { spool: $event })"
        />
        <p v-if="row.material && !row.spool" class="muted">{{ t('spools.wanted', { material: row.material }) }}</p>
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
