<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Material } from '@/api/client';
import { useMeasures } from '@/i18n/format';
import { priceOf, type Typed } from '@/settings';

import UiField from './UiField.vue';
import UiStatus from './UiStatus.vue';

/**
 * What a kilogram of each material costs. The spools say it when they can: nothing is typed for
 * those. Like SettingFields, it has no box of its own.
 */
const props = defineProps<{
  setting: string;
  materials: Material[];
  /** Who knows the spools. */
  source?: string;
  /** Unknown until an example was worked out with it. */
  currency?: string;
}>();
const values = defineModel<Typed>({ required: true });
const { t } = useI18n();
const { amount, money } = useMeasures();

/** A list of names must not fill the window. */
const NAMED = 3;

const typed = ({ name }: Material) => values.value[priceOf(props.setting, name)] ?? '';
const type = ({ name }: Material, value: string) =>
  (values.value = { ...values.value, [priceOf(props.setting, name)]: value });

const write = (price: number) => (props.currency ? money(price, props.currency) : amount(price));
function range({ lowest, highest }: Material): string {
  const [low, high] = [write(lowest ?? 0), write(highest ?? 0)];
  return low === high ? low : t('materials.range', { low, high });
}

const source = () => props.source ?? t('filament.manager');
const sentences = (...all: (string | false)[]) => all.filter(Boolean).join(' ');
const spoolsOf = ({ spools, unpriced }: Material) =>
  sentences(
    t('materials.spools', { n: spools, source: source() }, spools),
    t('materials.by_colour'),
    unpriced > 0 && t('materials.unpriced', unpriced),
  );
const filesOf = (material: Material) =>
  sentences(
    t('materials.files', material.files),
    material.spools > 0 && t('materials.no_price', { n: material.spools, source: source() }, material.spools),
    !typed(material).trim() && t('materials.usual'),
  );
function zeros({ zero }: Material): string {
  const more = zero.length - NAMED;
  const names = [...zero.slice(0, NAMED), ...(more > 0 ? [`+${more}`] : [])].join(', ');
  return t('filament.zero_of', { source: source(), names });
}
</script>

<template>
  <template v-for="material in materials" :key="material.name">
    <!-- On the same lines as the fields next to it. -->
    <div v-if="material.lowest !== null" class="known">
      <p class="name">{{ material.name }}</p>
      <p class="price">{{ range(material) }}</p>
      <div class="notes">
        <p>{{ spoolsOf(material) }}</p>
        <UiStatus v-if="material.zero.length" kind="warning">{{ zeros(material) }}</UiStatus>
      </div>
    </div>
    <UiField
      v-else
      :model-value="typed(material)"
      :label="material.name"
      :hint="filesOf(material)"
      inputmode="decimal"
      pattern="[0-9]*[.,]?[0-9]*"
      autocomplete="off"
      maxlength="20"
      @update:model-value="type(material, $event)"
    />
  </template>
</template>

<style scoped>
.known {
  display: grid;
  grid-row: var(--field-span, auto);
  grid-template-rows: var(--field-lines, none);
  gap: var(--space-1);
}

.name {
  align-self: var(--field-label, auto);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.price {
  display: flex;
  align-items: center;
  min-height: var(--touch);
  font-weight: var(--weight-strong);
}

.notes {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  color: var(--text-muted);
  font-size: var(--text-sm);
}
</style>
