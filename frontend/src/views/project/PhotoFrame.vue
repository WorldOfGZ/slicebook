<script setup lang="ts">
import { computed, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Photo } from '@/api/client';
import { cut } from '@/framing';

/**
 * A whole photo, and over it what small pictures show of it. The frame slides along the photo, with
 * a finger, a mouse or the arrows.
 */
const props = defineProps<{ photo: Photo; address: string }>();
/** From 0, the top or the left of the photo, to 100. */
const framing = defineModel<number>({ required: true });
const { t } = useI18n();

const STEP = 2;
const whole = useTemplateRef<HTMLElement>('whole');
const kept = computed(() => cut(props.photo));
const place = computed(() => {
  const { upright, share } = kept.value;
  const [start, length] = upright ? ['top', 'height'] : ['left', 'width'];
  return { [start]: `${framing.value * (1 - share)}%`, [length]: `${share * 100}%` };
});

function move(to: number): void {
  framing.value = Math.round(Math.min(100, Math.max(0, to)));
}

/** Where the finger went down, and where the frame was. */
let from: { at: number; framing: number } | undefined;
const along = (event: PointerEvent) => (kept.value.upright ? event.clientY : event.clientX);

function take(event: PointerEvent): void {
  if (event.button) return;
  (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
  from = { at: along(event), framing: framing.value };
}

function slide(event: PointerEvent): void {
  if (!from || !whole.value) return;
  const { upright, share } = kept.value;
  const length = upright ? whole.value.clientHeight : whole.value.clientWidth;
  move(from.framing + ((along(event) - from.at) / (length * (1 - share))) * 100);
}

function press(event: KeyboardEvent): void {
  const to = {
    ArrowUp: framing.value - STEP,
    ArrowLeft: framing.value - STEP,
    ArrowDown: framing.value + STEP,
    ArrowRight: framing.value + STEP,
    Home: 0,
    End: 100,
  }[event.key];
  if (to === undefined) return;
  event.preventDefault();
  move(to);
}
</script>

<template>
  <div ref="whole" class="whole" :style="{ '--ratio': photo.width / photo.height }">
    <img :src="address" :alt="photo.caption" draggable="false" />
    <div
      class="frame"
      :class="{ upright: kept.upright }"
      :style="place"
      role="slider"
      tabindex="0"
      :aria-label="t('photos.framing')"
      :aria-orientation="kept.upright ? 'vertical' : 'horizontal'"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuenow="framing"
      @pointerdown="take"
      @pointermove="slide"
      @pointerup="from = undefined"
      @pointercancel="from = undefined"
      @keydown="press"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 9 5-5 5 5M7 15l5 5 5-5" /></svg>
    </div>
  </div>
</template>

<style scoped>
.whole {
  position: relative;
  /* Not "hidden": a window that is too long would then squeeze it, and the photo would run over the
     words below. */
  overflow: clip;
  /* On a phone, the button that saves stays in sight. */
  width: min(100%, 44dvh * var(--ratio));
  margin-inline: auto;
  border-radius: var(--radius-sm);
  aspect-ratio: var(--ratio);
}

img {
  display: block;
  width: 100%;
  height: 100%;
}

/* What is around it is cut: it shows through a veil. */
.frame {
  position: absolute;
  inset: 0;
  border: 3px solid var(--on-photo);
  border-radius: var(--radius-sm);
  box-shadow: 0 0 0 100vmax var(--veil);
  cursor: ew-resize;
  /* The other direction still scrolls the window. */
  touch-action: pan-y;
  user-select: none;
}

.frame.upright {
  cursor: ns-resize;
  touch-action: pan-x;
}

.frame:focus-visible {
  outline: var(--focus-ring);
  outline-offset: -6px;
}

/* On the side, where it hides the least of the object. */
svg {
  position: absolute;
  inset: auto 50% var(--space-2) auto;
  width: 2.25rem;
  padding: var(--space-1);
  border-radius: var(--radius-pill);
  background: var(--veil);
  fill: none;
  stroke: var(--on-photo);
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 2.5;
  transform: translateX(50%) rotate(90deg);
}

.upright svg {
  inset: 50% var(--space-2) auto auto;
  transform: translateY(-50%);
}
</style>
