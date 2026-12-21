<script setup lang="ts">
/** How far something is, from 0 to 1. */
defineProps<{ label: string; value: number }>();
</script>

<template>
  <div
    class="progress"
    role="progressbar"
    :aria-label="label"
    aria-valuemin="0"
    aria-valuemax="100"
    :aria-valuenow="Math.round(value * 100)"
  >
    <span :style="{ width: `${value * 100}%` }" />
  </div>
</template>

<style scoped>
.progress {
  height: var(--space-2);
  overflow: hidden;
  border-radius: var(--radius-pill);
  background: var(--line);
}

span {
  display: block;
  height: 100%;
  background: var(--text);
  transition: width var(--duration);
}
</style>
