<script setup lang="ts">
import { computed } from 'vue';

import type { Spool } from '@/api/client';
import { drawnColor, shareOf } from '@/spools';

/**
 * A spool with what is left on it. Two pictures were drawn once for each level, with the light of
 * every object (scripts/draw-spools.mjs): the spool, and the light on its filament, which the colour
 * goes through.
 */
const props = defineProps<{ spool: Pick<Spool, 'color' | 'left' | 'full'> }>();

const LEVELS = 10;
const PICTURES = import.meta.glob<string>('@/assets/spools/*.webp', { eager: true, import: 'default', query: '?url' });
const addressOf = (name: string, level: number) =>
  Object.entries(PICTURES).find(([path]) => path.endsWith(`/${name}-${level}.webp`))?.[1];

const level = computed(() => {
  const share = shareOf(props.spool);
  // A little is not nothing.
  return share > 0 ? Math.max(1, Math.round(share * LEVELS)) : 0;
});
const light = computed(() => addressOf('light', level.value));
</script>

<template>
  <span class="spool">
    <img :src="addressOf('spool', level)" width="640" height="480" alt="" />
    <span
      v-if="light"
      class="filament"
      :style="{ background: drawnColor(spool.color), maskImage: `url(${light})` }"
    />
  </span>
</template>

<style scoped>
.spool {
  position: relative;
  display: block;
}

img {
  display: block;
  width: 100%;
  height: auto;
}

.filament {
  position: absolute;
  inset: 0;
  mask-size: 100% 100%;
}
</style>
