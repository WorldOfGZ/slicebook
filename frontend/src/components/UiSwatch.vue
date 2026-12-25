<script setup lang="ts">
import type { FilamentLook } from '@/api/client';
import { swatchOf } from '@/looks';

/** The colours of a filament. Decorative: its name is always next to it, or given to who cannot see it. */
defineProps<{ color: string | null; look?: FilamentLook | null | undefined }>();
</script>

<template>
  <span class="swatch" :style="{ background: swatchOf({ color, look }) }" />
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
