<script setup lang="ts">
const SHAPES = {
  close: 'M4 4l8 8M12 4l-8 8',
  home: 'M2.7 7.4 8 2.7l5.3 4.7v5.9H10V9.3H6v4H2.7z',
  settings: 'M2.7 4.7h4M10 4.7h3.3M2.7 11.3H6M9.3 11.3h4M6.7 4.7a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0M6 11.3a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0',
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
