<script setup lang="ts">
import { encode } from 'uqr';
import { computed } from 'vue';

/** A QR code, drawn here: its content never leaves the browser. */
const props = defineProps<{
  value: string;
  label: string;
  /** On paper, which gets scratched: it can still be read with a part of it missing. */
  sturdy?: boolean;
}>();
const code = computed(() => {
  const { data, size } = encode(props.value, { border: 2, ecc: props.sturdy ? 'M' : 'L' });
  const dots = data.flatMap((row, y) => row.flatMap((on, x) => (on ? [`M${x} ${y}h1v1h-1z`] : [])));
  return { size, path: dots.join('') };
});
</script>

<template>
  <svg :viewBox="`0 0 ${code.size} ${code.size}`" role="img" :aria-label="label">
    <path :d="code.path" />
  </svg>
</template>

<style scoped>
/* Dark on light in both themes: many readers fail on the opposite. */
svg {
  width: 12rem;
  border-radius: var(--radius-sm);
  background: var(--qr-paper);
  fill: var(--qr-ink);
  shape-rendering: crispedges;
}
</style>
