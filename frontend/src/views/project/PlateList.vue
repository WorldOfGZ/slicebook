<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Plate } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import { useMeasures } from '@/i18n/format';

import { type Chosen, pictureOf } from './files';

/** The plates of a file: what each one takes, in time and in filament. */
const props = defineProps<{ projectId: string; chosen: Chosen; plates: Plate[]; current?: number }>();
const emit = defineEmits<{ select: [plate: number] }>();
const { t } = useI18n();
const { duration, grams } = useMeasures();

function describe({ seconds, grams: weight, filaments, objects }: Plate): string {
  const types = [...new Set(filaments.map(({ type }) => type).filter(Boolean))].join(' + ');
  const known = [seconds && duration(seconds), weight && grams(weight), types].filter(Boolean);
  return known.join(', ') || objects.join(', ');
}
const nameOf = ({ number, name }: Plate) =>
  name ? t('files.plate_named', { number, name }) : t('files.plate', { number });
const drawn = (plate: Plate) =>
  plate.picture ? pictureOf(props.chosen, plate.number) : undefined;
</script>

<template>
  <ul>
    <li v-for="plate in plates" :key="plate.number">
      <button
        type="button"
        :aria-current="(plates.length > 1 && plate.number === current) || undefined"
        @click="emit('select', plate.number)"
      >
        <ProjectPicture :project-id="projectId" :object="drawn(plate)" />
        <span class="text">
          <strong>{{ nameOf(plate) }}</strong>
          <span class="muted">{{ describe(plate) }}</span>
          <span v-if="plate.filaments.some(({ color }) => color)" class="colors" aria-hidden="true">
            <span
              v-for="(filament, index) in plate.filaments"
              :key="index"
              :style="{ background: filament.color ?? 'none' }"
            />
          </span>
        </span>
      </button>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: grid;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

button {
  display: grid;
  grid-template-columns: 4rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  width: calc(100% + 2 * var(--space-3));
  margin-inline: calc(var(--space-3) * -1);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  text-align: left;
  cursor: pointer;
}

button:hover {
  background: var(--surface-hover);
}

button[aria-current] {
  box-shadow: inset 4px 0 0 var(--action);
}

.text {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.colors {
  display: flex;
  gap: var(--space-1);
  margin-top: var(--space-1);
}

.colors span {
  width: 1rem;
  height: 0.5rem;
  border: 1px solid var(--line-control);
  border-radius: 3px;
}
</style>
