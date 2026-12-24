<script setup lang="ts">
/** The colour of a filament. Decorative: its name is always next to it, or given to who cannot see it. */
defineProps<{ color: string | null }>();
</script>

<template>
  <span class="swatch" :style="{ background: color ?? 'none' }" />
</template>

<style scoped>
.swatch {
  flex: none;
  width: 0.875rem;
  height: 0.875rem;
  border: 1px solid var(--line-control);
  border-radius: 50%;
}
</style>
