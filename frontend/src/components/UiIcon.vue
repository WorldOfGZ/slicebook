<script setup lang="ts">
const SHAPES = {
  close: 'M4 4l8 8M12 4l-8 8',
  help: 'M6 6.2a2 2 0 1 1 2.9 1.8c-.6.3-.9.7-.9 1.4M8 11.6v.1',
} as const;

defineProps<{ name: keyof typeof SHAPES }>();
</script>

<template>
  <svg class="icon" viewBox="0 0 16 16" aria-hidden="true">
    <path :d="SHAPES[name]" />
  </svg>
</template>

<style scoped>
.icon {
  width: 1em;
  height: 1em;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}
</style>
