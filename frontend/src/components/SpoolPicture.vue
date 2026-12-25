<script setup lang="ts">
import { computed } from 'vue';

import { isDrawn, type Painted } from '@/looks';
import { drawnColor, shareOf } from '@/spools';
import { marksOf, PLACE } from '@/turns';

/**
 * A spool with what is left on it. Two pictures were drawn once for each level, with the light of
 * every object (scripts/draw-spools.mjs): the spool, and the light on its filament, which the colour
 * goes through. A filament that is not one plain colour is drawn there, turn by turn.
 */
const props = defineProps<{ spool: Painted & { left: number | null; full: number | null } }>();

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

const has = (finish: string) => props.spool.look?.finishes.some((one) => one === finish);
/** What is behind shows through: the spool is drawn without its filament. */
const clear = computed(() => has('translucent'));
const marks = computed(() => (isDrawn(props.spool) ? marksOf(props.spool, level.value / LEVELS) : []));
const mask = computed(() => {
  const once = `url(${light.value})`;
  // What glows has hardly any shade: the same light, three times over.
  return has('glow') ? [once, once, once].join(', ') : once;
});
</script>

<template>
  <span class="spool">
    <img :src="addressOf('spool', clear ? 0 : level)" width="640" height="480" alt="" />
    <span
      v-if="light"
      class="filament"
      :class="{ clear }"
      :style="{ background: drawnColor(spool.color), maskImage: mask }"
    >
      <svg v-if="marks.length" viewBox="0 0 640 480" aria-hidden="true">
        <g :transform="PLACE" stroke-linecap="round" stroke-linejoin="round">
          <path v-for="(mark, index) in marks" :key="index" v-bind="mark" />
        </g>
      </svg>
    </span>
  </span>
</template>

<style scoped>
.spool {
  position: relative;
  display: block;
}

img,
svg {
  display: block;
  width: 100%;
  height: auto;
}

.filament {
  position: absolute;
  inset: 0;
  mask-size: 100% 100%;
}

.clear {
  opacity: 0.65;
}
</style>
