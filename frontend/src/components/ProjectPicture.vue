<script setup lang="ts">
/**
 * What stands for a project: one of its photos, or the empty plate its object will stand on.
 * Decorative: the title is always next to it.
 */
defineProps<{ projectId: string; photoId: string | null; full?: boolean }>();

/** Lines of the plate, seen from the angle of every object. */
const LINES = [1, 2, 3, 4, 5].flatMap((step) => {
  const x = 100 - step * 15;
  const y = 10 + step * 8.66;
  return [
    `M${x} ${y} l90 51.96`,
    `M${200 - x} ${y} l-90 51.96`,
  ];
});
</script>

<template>
  <div class="picture" :class="{ full }">
    <img
      v-if="photoId"
      :src="`/api/v1/projects/${projectId}/photos/${photoId}/${full ? 'content' : 'preview'}`"
      alt=""
      :loading="full ? 'eager' : 'lazy'"
    />
    <svg v-else viewBox="0 0 200 126" aria-hidden="true">
      <path class="plate" d="M100 10 190 61.96 100 113.92 10 61.96z" />
      <path v-for="line in LINES" :key="line" :d="line" />
    </svg>
  </div>
</template>

<style scoped>
.picture {
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  min-height: 0;
}

img {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-md);
  object-fit: cover;
}

.full {
  aspect-ratio: auto;
}

.full img {
  width: auto;
  height: auto;
  max-height: 60dvh;
}

svg {
  width: 100%;
  max-width: 34rem;
  fill: none;
  stroke: var(--line);
}

path {
  vector-effect: non-scaling-stroke;
}

.plate {
  stroke: var(--line-control);
}
</style>
