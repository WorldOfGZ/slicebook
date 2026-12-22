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

/** A plate can hold a hundred objects: name the first ones. */
const NAMED = 3;

function describe({ seconds, grams: weight, filaments, objects }: Plate): string {
  const types = [...new Set(filaments.map(({ type }) => type).filter(Boolean))].join(' + ');
  const known = [seconds && duration(seconds), weight && grams(weight), types].filter(Boolean);
  if (known.length) return known.join(', ');
  const more = objects.length - NAMED;
  return more > 1
    ? t('files.objects_more', { names: objects.slice(0, NAMED).join(', '), n: more })
    : objects.join(', ');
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
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
  margin: 0 calc(var(--space-3) * -1);
  padding: 0;
  list-style: none;
}

button {
  display: grid;
  grid-template-columns: 4rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  width: 100%;
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

button:focus-visible {
  outline-offset: -2px;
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
  overflow-wrap: anywhere;
}

.muted {
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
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

/* Next to the object, the list keeps its size and scrolls */
@media (width >= 64rem) {
  ul {
    max-height: min(28rem, 45dvh);
    overflow-y: auto;
    overscroll-behavior: contain;
    scrollbar-width: thin;
  }
}
</style>
