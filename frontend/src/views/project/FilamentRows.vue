<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Spool } from '@/api/client';
import { nameOf } from '@/colors';
import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiPicker, { type Choice } from '@/components/UiPicker.vue';
import { useMeasures } from '@/i18n/format';
import type { Painted } from '@/looks';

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

/** "Yellow" finds a spool that its maker calls "Sunrise". */
const colorNames = ({ color, look }: Painted) =>
  (look?.colors.length ? look.colors : [color]).map((one) => one && t(`color.${nameOf(one)}`));
const listed = computed(() =>
  props.spools.map((one): Choice => {
    const { id, number, name, brand, material, left, location, color, look } = one;
    return {
      value: id,
      label: name,
      about: [material, left !== null && t('spools.left', { weight: grams(left) })].filter(Boolean).join(', '),
      more: location ?? '',
      painted: { color, look },
      words: [number, name, brand, material, location, ...colorNames(one)].filter(Boolean).join(' '),
    };
  }),
);
const found = (id: string) => props.spools.find((one) => one.id === id);
const painted = (row: Row): Painted => {
  const spool = found(row.spool);
  const { color, look } = spool?.color ? spool : row;
  return { color, look };
};
function choicesOf(row: Row): Choice[] {
  const { spool, kept, likely = [] } = row;
  const none: Choice = { value: '', label: t('spools.none') };
  const options = listed.value.map((one) => ({ ...one, warning: lacks(row, one.value) ? t('spools.too_light') : undefined }));
  // One that its manager does not have any more: a print keeps it.
  const gone = kept && !found(kept.id)
    ? [{ value: kept.id, label: t('spools.gone', { name: kept.name, source: kept.source ?? t('filament.manager') }), words: kept.name }]
    : [];
  // With a single one, chosen already, there is nothing to look for.
  if (!likely.some((id) => id !== spool)) return [none, ...options, ...gone];
  const first = likely.flatMap((id) => options.filter(({ value }) => value === id));
  const others = options.filter(({ value }) => !likely.includes(value));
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

/** What is left on a spool that is too light for a row. */
function lacks(row: Row, id: string): { left: number } | undefined {
  const spool = found(id);
  // Used by this print: what is left is what it did not take.
  if (!spool || spool.left === null || servedFor(spool, props.job)) return undefined;
  return Number(row.grams) > spool.left ? { left: spool.left } : undefined;
}
/** Said, not refused: people may know better than the numbers. */
function missing(row: Row): string | undefined {
  const short = lacks(row, row.spool);
  return short && t('spools.short', { weight: grams(short.left) });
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
      <div class="spool">
        <UiPicker
          :model-value="row.spool"
          :label="t('spools.spool', { number: index + 1 })"
          :choices="choicesOf(row)"
          :painted="painted(row)"
          :search="t('spools.find')"
          :hint="t('spools.find_by')"
          :empty="t('spools.not_found')"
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
  grid-template-columns: minmax(0, 1fr) 6rem;
  align-items: start;
  gap: var(--space-2);
}

.names {
  /* As close to the fields as any other label */
  margin-bottom: calc(var(--space-1) - var(--space-3));
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

/* The field of a spool has two lines, and the one of its weight the same height. */
.row {
  --touch: 3.5rem;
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
