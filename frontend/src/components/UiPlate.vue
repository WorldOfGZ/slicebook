<script setup lang="ts">
/** The empty plate that an object will stand on. Decorative: a text always goes with it. */

/** Its lines, seen from the angle of every object. */
const LINES = [1, 2, 3, 4, 5].flatMap((step) => {
  const x = 100 - step * 15;
  const y = 10 + step * 8.66;
  return [`M${x} ${y} l90 51.96`, `M${200 - x} ${y} l-90 51.96`];
});
</script>

<template>
  <svg viewBox="0 0 200 126" aria-hidden="true">
    <path class="edge" d="M100 10 190 61.96 100 113.92 10 61.96z" />
    <path v-for="line in LINES" :key="line" :d="line" />
  </svg>
</template>

<style scoped>
svg {
  width: 100%;
  max-width: 34rem;
  fill: none;
  stroke: var(--line);
}

path {
  vector-effect: non-scaling-stroke;
}

.edge {
  stroke: var(--line-control);
}
</style>
