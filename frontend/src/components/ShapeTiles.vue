<script setup lang="ts">
import { useId } from 'vue';

import type { ArticleShape } from '@/api/client';

import ArticlePicture from './ArticlePicture.vue';

/** One answer among a few drawings. Each has its name under it. */
defineProps<{
  legend: string;
  /** A wide one is a line under the others, for what is none of them. */
  tiles: readonly { value: string; name: string; shape: ArticleShape; wide?: boolean }[];
  required?: boolean;
}>();
const value = defineModel<string>({ required: true });
const name = useId();
</script>

<template>
  <fieldset>
    <legend>{{ legend }}</legend>
    <!-- Safari gives the legend of a grid a cell of its own, in the place of a drawing. -->
    <div class="shapes">
      <label v-for="one in tiles" :key="one.value" :class="{ wide: one.wide }">
        <input v-model="value" type="radio" :name="name" :value="one.value" :required="required" class="visually-hidden" />
        <ArticlePicture :shape="one.shape" />
        <span>{{ one.name }}</span>
      </label>
    </div>
  </fieldset>
</template>

<style scoped>
fieldset {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.shapes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(5.5rem, 1fr));
  gap: var(--space-2);
}

legend {
  margin-bottom: var(--space-2);
  padding: 0;
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

label {
  position: relative;
  display: grid;
  align-content: end;
  gap: var(--space-2);
  min-height: 5.25rem;
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--surface-control);
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
  cursor: pointer;
}

/* Its name is under those of the second column. */
.wide {
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: center;
  min-height: 0;
}

.wide span {
  grid-column: 2 / -1;
  padding-left: var(--space-3);
}

label:hover {
  background: var(--surface-hover);
}

label:has(:checked) {
  background: var(--surface-hover);
  box-shadow: inset 0 0 0 2px var(--text);
  font-weight: var(--weight-strong);
}

label:has(:focus-visible) {
  outline: var(--focus-ring);
  outline-offset: 2px;
}

@media (width >= 40rem) {
  .shapes {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}
</style>
