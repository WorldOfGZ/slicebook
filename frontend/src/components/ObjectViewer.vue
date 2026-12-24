<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import UiButton from '@/components/UiButton.vue';
import UiIcon from '@/components/UiIcon.vue';
import { compare, load } from '@/three/reader';
import { Refused } from '@/three/refused';
import { type Look, type Snapshot, Stage } from '@/three/stage';
import { turnObject } from '@/three/turn';
import type { Compared, Loaded, Source } from '@/three/worker';

/** An object in three dimensions, alone or compared with another version. */
export interface Shown {
  shape: Loaded['shape'];
  color: string;
  /** The file gives several colours. */
  colored: boolean;
  /** Whether its file says nothing about its colour. */
  plain: boolean;
  /** The side it lies on. */
  side: number;
  /** A light copy made on the way, for the next time (docs/adr/0019). */
  light?: Uint8Array;
  draw: () => Promise<Snapshot>;
}
export type Difference = Pick<Compared, 'added' | 'removed' | 'before' | 'after' | 'same' | 'recolored'>;

const props = defineProps<{
  name: string;
  source: Source;
  previous?: Source;
  /** The colour someone chose. Without it, the one of the file, or the usual one. */
  color?: string | null;
}>();
/** The whole screen for the object. */
const large = defineModel<boolean>('large', { default: false });
const emit = defineEmits<{
  loaded: [object: Shown];
  compared: [difference: Difference];
  failed: [problem: unknown];
  /** The object is there, and the difference is not. */
  uncompared: [problem: unknown];
}>();

/** White filament, the most common one. */
const USUAL = '#e8e6e0';

const { t } = useI18n();
const canvas = useTemplateRef<HTMLCanvasElement>('canvas');
const busy = ref(true);
const loaded = shallowRef<Loaded>();
/** How far a comparison is, from 0 to 1, and what stopped it. */
const share = ref(0);
/** The object asked for is on screen, and not the one before nor nothing. */
const there = ref(false);
const gaveUp = shallowRef<{ problem: unknown }>();
let stage: Stage | undefined;
let asked = 0;

/** A file that the server does not give says nothing of this device: name it. */
const reason = computed(() => {
  const problem = gaveUp.value?.problem;
  if (!(problem instanceof Refused)) return t('viewer.gave_up');
  const { number = '' } = [props.source, props.previous].find((one) => one?.url === problem.url) ?? {};
  return t(problem.code === 'file_missing' ? 'viewer.missing' : 'viewer.refused', { number });
});

const colorOf = (object?: Loaded) => props.color ?? object?.color ?? USUAL;

const system = window.matchMedia('(prefers-color-scheme: dark)');

function look(): Look {
  // The browser works the colour out for the theme in use.
  const probe = document.createElement('span');
  probe.style.color = 'var(--change)';
  document.body.append(probe);
  const change = getComputedStyle(probe).color;
  probe.remove();
  const chosen = document.documentElement.dataset.theme;
  return {
    color: colorOf(loaded.value),
    change,
    dark: chosen ? chosen === 'dark' : system.matches,
  };
}
const restyle = () => stage?.setLook(look());

async function show(same = false): Promise<void> {
  asked += 1;
  const turn = asked;
  // Someone may ask for a comparison before the object is there: no angle was chosen yet.
  const keepView = same && there.value;
  busy.value = true;
  gaveUp.value = undefined;
  share.value = 0;
  if (!keepView) there.value = false;
  try {
    const { side = 0 } = props.source;
    const read = await load(props.source, (done) => {
      if (turn === asked) share.value = done;
    });
    const object = turnObject(read, side);
    if (turn !== asked || !stage) return;
    loaded.value = object;
    restyle();
    stage.set(object, { keepView });
    there.value = true;
    emit('loaded', {
      shape: object.shape,
      color: colorOf(object),
      colored: !!object.colors,
      plain: !object.colors && !object.color,
      side,
      light: object.light,
      draw: () => (stage as Stage).snapshot(),
    });
    if (!props.previous) return;
    share.value = 0;
    try {
      const found = await compare(props.source, props.previous, (done) => {
        if (turn === asked) share.value = done;
      });
      if (turn !== asked) return;
      const { current, gone, marks, ...numbers } = found;
      // The same shape keeps its colours: they are all there is to see.
      if (!numbers.same) stage.set(current, { marks, gone, keepView: true });
      emit('compared', numbers);
    } catch (problem) {
      if (turn !== asked) return;
      // The object itself is still worth seeing.
      gaveUp.value = { problem };
      emit('uncompared', problem);
    }
  } catch (problem) {
    if (turn === asked) emit('failed', problem);
  } finally {
    if (turn === asked) busy.value = false;
  }
}

const resizing = new ResizeObserver(([entry]) => {
  if (entry) stage?.resize(entry.contentRect.width, entry.contentRect.height);
});
const theme = new MutationObserver(restyle);

onMounted(() => {
  if (!canvas.value) return;
  try {
    stage = new Stage(canvas.value, look());
  } catch (problem) {
    // This browser has no WebGL, or not any more.
    emit('failed', problem);
    return;
  }
  resizing.observe(canvas.value);
  theme.observe(document.documentElement, { attributeFilter: ['data-theme'] });
  system.addEventListener('change', restyle);
  stage.setFree(large.value);
  document.documentElement.classList.toggle('still', large.value);
  if (large.value) document.addEventListener('keydown', onEscape);
  void show();
});
onBeforeUnmount(() => {
  document.documentElement.classList.remove('still');
  document.removeEventListener('keydown', onEscape);
  asked += 1;
  resizing.disconnect();
  theme.disconnect();
  system.removeEventListener('change', restyle);
  stage?.dispose();
  stage = undefined;
});

// One by one: a list made each time would always be another one, and draw everything again.
watch(
  [() => props.source.url, () => props.source.plate, () => props.source.side, () => props.previous?.side, () => props.previous?.url, () => props.color],
  ([url, plate, side], [oldUrl, oldPlate, oldSide]) =>
    void show(url === oldUrl && plate === oldPlate && side === oldSide),
);

const onEscape = (event: KeyboardEvent) => {
  if (event.key === 'Escape') large.value = false;
};
const viewer = useTemplateRef<HTMLElement>('viewer');
watch(large, (now) => {
  stage?.setFree(now);
  document.documentElement.classList.toggle('still', now);
  if (now) document.addEventListener('keydown', onEscape);
  else document.removeEventListener('keydown', onEscape);
  // The keyboard goes on where the object is.
  if (now) viewer.value?.querySelector<HTMLElement>('.close')?.focus();
});

/** A tap on the object is the shortest way to it. */
let touched: { x: number; y: number; at: number } | undefined;
function onDown(event: PointerEvent): void {
  touched = event.pointerType === 'touch' && event.isPrimary
    ? { x: event.clientX, y: event.clientY, at: event.timeStamp }
    : undefined;
}
function onUp(event: PointerEvent): void {
  if (!touched || large.value) return;
  const far = Math.hypot(event.clientX - touched.x, event.clientY - touched.y);
  if (far < 8 && event.timeStamp - touched.at < 400) large.value = true;
}

function turn(event: KeyboardEvent): void {
  const angle = { ArrowLeft: -0.2, ArrowRight: 0.2 }[event.key];
  if (!angle) return;
  event.preventDefault();
  stage?.turn(angle);
}
</script>

<template>
  <div
    ref="viewer"
    class="viewer"
    :class="{ large }"
    :aria-busy="busy"
    :role="large ? 'dialog' : undefined"
    :aria-modal="large || undefined"
    :aria-label="large ? name : undefined"
  >
    <!-- A picture of the object, rather than nothing, until it is there. -->
    <div v-if="!there" class="waiting"><slot name="waiting" /></div>
    <!-- The arrows turn the object, which a pointer does by dragging. -->
    <!-- eslint-disable vuejs-accessibility/no-static-element-interactions -->
    <canvas
      ref="canvas"
      :class="{ there }"
      tabindex="0"
      role="img"
      :aria-label="t('viewer.label', { name })"
      @keydown="turn"
      @pointerdown="onDown"
      @pointerup="onUp"
    />
    <!-- eslint-enable vuejs-accessibility/no-static-element-interactions -->
    <div v-if="large" class="top">
      <strong>{{ name }}</strong>
      <UiButton class="close" @click="large = false"><UiIcon name="close" />{{ t('common.close') }}</UiButton>
    </div>
    <div class="bottom">
      <p v-if="busy" role="status">
        {{ t(previous && there ? 'viewer.comparing' : 'viewer.loading', { percent: Math.round(share * 100) }) }}
      </p>
      <p v-else-if="gaveUp && previous" role="alert">
        {{ reason }}
        <button type="button" class="again" @click="show(true)">{{ t('common.retry') }}</button>
      </p>
      <template v-if="large">
        <slot />
        <p class="hint">{{ t('viewer.gestures') }}</p>
        <UiButton @click="stage?.reset()">{{ t('viewer.reset') }}</UiButton>
      </template>
      <UiButton v-else class="enlarge" @click="large = true">
        <UiIcon name="expand" />{{ t('viewer.enlarge') }}
      </UiButton>
    </div>
  </div>
</template>

<style scoped>
.viewer {
  position: relative;
  min-width: 0;
  height: 100%;
  min-height: min(20rem, 55dvh);
}

canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: var(--radius-md);
  cursor: grab;
}

canvas:not(.there) {
  opacity: 0;
}

.waiting {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
  place-items: center;
  pointer-events: none;
}

.large .waiting {
  inset: 4rem 0 11rem;
}

canvas:active {
  cursor: grabbing;
}

.bottom {
  position: absolute;
  inset: auto 0 0;
  display: grid;
  justify-items: center;
  gap: var(--space-2);
  /* Between the buttons, the finger touches the object. */
  pointer-events: none;
}

.bottom > * {
  pointer-events: auto;
}

p {
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-pill);
  background: var(--surface-raised);
  font-size: var(--text-sm);
  text-align: center;
}

.enlarge {
  --button-side: var(--space-4);

  justify-self: end;
}

.again {
  min-height: var(--touch);
  padding: 0;
  border: 0;
  background: none;
  font-weight: var(--weight-strong);
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}

/* Above everything, navigation included */
.large {
  position: fixed;
  z-index: 2;
  inset: 0;
  background: var(--surface-page);
}

.large canvas {
  inset: 4rem 0 auto;
  height: calc(100% - 15rem);
  border-radius: 0;
}

.top {
  --button-side: var(--space-4);

  position: absolute;
  inset: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  padding: max(var(--space-4), env(safe-area-inset-top)) var(--gutter) 0;
}

.large .bottom {
  padding: 0 var(--gutter) max(var(--space-4), env(safe-area-inset-bottom));
}

.hint {
  background: none;
  color: var(--text-muted);
}

:global(html.still) {
  overflow: hidden;
}
</style>
