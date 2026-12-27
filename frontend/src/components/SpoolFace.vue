<script setup lang="ts">
import { type Painted, swatchOf } from '@/looks';

/** A spool from its side, next to the drawings of the articles: what its filament looks like. */
defineProps<{ paint: Painted }>();
</script>

<template>
  <span class="face" :style="{ background: swatchOf(paint) }" aria-hidden="true" />
</template>

<style scoped>
.face {
  position: relative;
  display: block;
  aspect-ratio: 1;
  border: 1px solid var(--metal-line);
  border-radius: 50%;
}

/* What the filament is wound on, and its hole */
.face::before,
.face::after {
  position: absolute;
  inset: 24%;
  border-radius: 50%;
  background: var(--metal-light);
  content: '';
}

.face::after {
  inset: 39%;
  background: var(--metal-hole);
}
</style>
