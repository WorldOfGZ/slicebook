<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ArticleShape } from '@/api/client';
import { SHAPES } from '@/drawings';

import ShapeTiles from './ShapeTiles.vue';

/** What the articles of a category look like. */
const value = defineModel<ArticleShape>({ required: true });
const { t } = useI18n();
const tiles = computed(() => SHAPES.map((shape) => ({ value: shape, name: t(`articles.shapes.${shape}`), shape })));
</script>

<template>
  <ShapeTiles v-model="value" :legend="t('articles.shape')" :tiles="tiles" />
</template>
