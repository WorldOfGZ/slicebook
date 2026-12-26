<script setup lang="ts">
import { computed } from 'vue';

import type { ArticleShape } from '@/api/client';
import { draw, LAYERS } from '@/drawings';

/** An article in grey, at the size that its name gives. Without a name, what it usually looks like. */
const props = defineProps<{ shape: ArticleShape; name?: string }>();
const layers = computed(() => {
  const drawing = draw(props.shape, props.name);
  return LAYERS.flatMap((layer) => (drawing[layer] ? [{ layer, path: drawing[layer] }] : []));
});
</script>

<template>
  <svg class="article" viewBox="0 0 32 16" aria-hidden="true">
    <path v-for="{ layer, path } in layers" :key="layer" :class="layer" :d="path" />
  </svg>
</template>

<style scoped>
.article {
  display: block;
  width: 100%;
}

.dark {
  fill: var(--metal-dark);
}

.mid {
  fill: var(--metal);
}

.light {
  fill: var(--metal-light);
}

.ring {
  fill: var(--metal-line);
}

.hole {
  fill: var(--metal-hole);
}

.back,
.marks,
.wire {
  fill: none;
  stroke: var(--metal-line);
  stroke-linecap: round;
  stroke-width: 1.1;
}

.marks {
  stroke-width: 0.3;
}

.wire {
  stroke: var(--metal);
}
</style>
