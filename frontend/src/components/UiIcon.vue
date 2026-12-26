<script setup lang="ts">
const SHAPES = {
  check: 'M3 8.5 6.5 12 13 4.5',
  close: 'M4 4l8 8M12 4l-8 8',
  down: 'M3.6 6.2 8 10.6l4.4-4.4',
  expand: 'M9.6 2.7h3.7v3.7M13.3 2.7 9 7M6.4 13.3H2.7V9.6M2.7 13.3 7 9',
  filament: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M8 6.2a1.8 1.8 0 1 0 0 3.6 1.8 1.8 0 1 0 0-3.6M10.3 4.2a4.4 4.4 0 0 1 1.9 2.4',
  home: 'M2.7 7.4 8 2.7l5.3 4.7v5.9H10V9.3H6v4H2.7z',
  prints: 'M3 13.3V2.7h10v10.6M3 5.4h10M8 5.4v1.9M6.4 7.3h3.2M5.6 13.3v-2.4h4.8v2.4M1.6 13.3h12.8',
  search: 'M7 2.6a4.4 4.4 0 1 0 0 8.8 4.4 4.4 0 1 0 0-8.8M10.3 10.3l3.4 3.4',
  back: 'M9.7 3.3 5 8l4.7 4.7',
  plus: 'M8 3.2v9.6M3.2 8h9.6',
  minus: 'M3.2 8h9.6',
  more: 'M3.4 8h.1M8 8h.1M12.6 8h.1',
  projects: 'M8 1.8l5.5 3.1v6.2L8 14.2l-5.5-3.1V4.9zM2.5 4.9 8 8l5.5-3.1M8 8v6.2',
  source: 'M3 13V3.2L13 13zM5.6 10.4V9l1.5 1.4z',
  sliced: 'M2.5 5.2 8 2.4l5.5 2.8L8 8zM2.5 8 8 10.8 13.5 8M2.5 10.8 8 13.6l5.5-2.8',
  document: 'M4 2.4h5.2L12 5.2v8.4H4zM9 2.4v3h3',
  settings: 'M2.7 4.7h4M10 4.7h3.3M2.7 11.3H6M9.3 11.3h4M6.7 4.7a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0M6 11.3a1.65 1.65 0 1 0 3.3 0 1.65 1.65 0 1 0-3.3 0',
  bold: 'M4.8 3h4a2.45 2.45 0 0 1 0 4.9h-4zM4.8 7.9h4.6a2.55 2.55 0 0 1 0 5.1H4.8z',
  italic: 'M7 3h4.6M4.4 13H9M9.3 3 6.7 13',
  heading: 'M4 3v10M12 3v10M4 8h8',
  list: 'M6.4 4h7M6.4 8h7M6.4 12h7M2.9 4h.1M2.9 8h.1M2.9 12h.1',
  numbers: 'M7.2 4h6.2M7.2 8h6.2M7.2 12h6.2M2.6 3.3l1-.6v3.2M2.5 10.6c.1-1.1 1.8-1.1 1.8 0 0 .9-1.8 1.4-1.8 2.7h1.9',
  quote: 'M3 3v10M6.4 5h7M6.4 8h7M6.4 11h4.4',
  link: 'M6.6 9.4l2.8-2.8M7.4 4.7l1.2-1.2a2.75 2.75 0 0 1 3.9 3.9l-1.2 1.2M8.6 11.3l-1.2 1.2a2.75 2.75 0 0 1-3.9-3.9l1.2-1.2',
  language: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M2.2 8h11.6M8 2.2c-3.2 3.6-3.2 8 0 11.6M8 2.2c3.2 3.6 3.2 8 0 11.6',
  theme: 'M8 2.2a5.8 5.8 0 1 0 0 11.6A5.8 5.8 0 1 0 8 2.2M8 2.2v11.6M10.6 3.2v9.6M12.6 5v6',
  filter: 'M2.7 4.4h10.6M4.8 8h6.4M6.9 11.6h2.2',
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
