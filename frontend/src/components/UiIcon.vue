<script setup lang="ts">
const SHAPES = {
  close: 'M4 4l8 8M12 4l-8 8',
  down: 'M3.6 6.2 8 10.6l4.4-4.4',
  expand: 'M9.6 2.7h3.7v3.7M13.3 2.7 9 7M6.4 13.3H2.7V9.6M2.7 13.3 7 9',
  filament: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M8 6.2a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 1 0 0-3.6M10.3 4.2a4.4 4.4 0 0 1 1.9 2.4',
  home: 'M2.7 7.4 8 2.7l5.3 4.7v5.9H10V9.3H6v4H2.7z',
  prints: 'M3 13.3V2.7h10v10.6M3 5.4h10M8 5.4v1.9M6.4 7.3h3.2M5.6 13.3v-2.4h4.8v2.4M1.6 13.3h12.8',
  search: 'M7 2.6a4.4 4.4 0 1 0 0 8.8 4.4 4.4 0 1 0 0-8.8M10.3 10.3l3.4 3.4',
  back: 'M9.7 3.3 5 8l4.7 4.7',
  more: 'M3.4 8h.1M8 8h.1M12.6 8h.1',
  projects: 'M8 1.8l5.5 3.1v6.2L8 14.2l-5.5-3.1V4.9zM2.5 4.9 8 8l5.5-3.1M8 8v6.2',
  settings: 'M2.7 4.7h4M10 4.7h3.3M2.7 11.3H6M9.3 11.3h4M6.7 4.7a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0M6 11.3a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0',
  language: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M2.2 8h11.6M8 2.2c-3.2 3.6-3.2 8 0 11.6M8 2.2c3.2 3.6 3.2 8 0 11.6',
  theme: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M8 2.2v11.6M10.6 3.2v9.6M12.6 5v6',
  help: 'M6 6.2a2 2 0 1 1 2.9 1.8c-.6.3-.9.7-.9 1.4M8 11.6v.1',
} as const;

export type IconName = keyof typeof SHAPES;
defineProps<{ name: IconName }>();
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
