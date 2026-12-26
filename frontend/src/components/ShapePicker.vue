<script setup lang="ts">
import { useId } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ArticleShape } from '@/api/client';
import { SHAPES } from '@/drawings';

import ArticlePicture from './ArticlePicture.vue';

/** What the articles of a category look like. Each drawing has its name under it. */
const value = defineModel<ArticleShape>({ required: true });
const { t } = useI18n();
const name = useId();
</script>

<template>
  <fieldset>
    <legend>{{ t('articles.shape') }}</legend>
    <!-- Safari gives the legend of a grid a cell of its own, in the place of a drawing. -->
    <div class="shapes">
      <label v-for="shape in SHAPES" :key="shape">
        <input v-model="value" type="radio" :name="name" :value="shape" class="visually-hidden" />
        <ArticlePicture :shape="shape" />
        <span>{{ t(`articles.shapes.${shape}`) }}</span>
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
