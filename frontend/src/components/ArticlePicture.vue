<script setup lang="ts">
import { computed } from 'vue';

import type { ArticleShape } from '@/api/client';
import { draw, drawLow, drawReal, LAYERS } from '@/drawings';

/** An article in grey, at the size that its name gives. Without a name, what it usually looks like. */
const props = defineProps<{
  shape: ArticleShape;
  name?: string;
  /** In a line of a list, without the room of a drawer over it. Or on paper, in real millimetres. */
  fit?: 'line' | 'paper';
}>();
const shown = computed(() => {
  const { shape, name, fit } = props;
  if (fit === 'line') return drawLow(shape, name);
  if (fit === 'paper') {
    const { wide, high, ...drawn } = drawReal(shape, name ?? '');
    return { ...drawn, size: { width: `${wide}mm`, height: `${high}mm` } };
  }
  return { drawing: draw(shape, name), view: '0 0 32 16' };
});
const layers = computed(() =>
  LAYERS.flatMap((layer) => {
    const path = shown.value.drawing[layer];
    return path ? [{ layer, path }] : [];
  }),
);
</script>

<template>
  <svg class="article" :viewBox="shown.view" :style="'size' in shown ? shown.size : undefined" aria-hidden="true">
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
