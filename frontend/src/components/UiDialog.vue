<script setup lang="ts">
import { useTemplateRef, watch } from 'vue';

import {
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from 'reka-ui';

import UiClose from './UiClose.vue';

/** A modal window. It opens from the bottom of the screen on a phone. */
const props = withDefaults(
  defineProps<{
    title: string;
    text?: string;
    /** For something to read or to write at length. */
    wide?: boolean;
    /** Whether a click next to the window leaves it open. Without a word, a form does. */
    kept?: boolean;
    /**
     * For a long list to choose from. Of what it holds, only the second element scrolls, between the
     * first one and the last one, and the window keeps its height whatever is found.
     */
    framed?: boolean;
  }>(),
  { text: undefined, kept: undefined },
);
const open = defineModel<boolean>('open', { default: false });
const top = useTemplateRef<HTMLElement>('top');

/** In milliseconds, as --double-tap. */
const DOUBLE_TAP = 500;
let opened = 0;
watch(open, (now) => now && (opened = performance.now()), { immediate: true });

/**
 * A finger slips, and what was typed or sent would be lost. The cross and Escape are meant. Nor does
 * the second click of a double one close what the first one has just opened.
 */
function onOutside(event: Event): void {
  const form = !!top.value?.parentElement?.querySelector('form');
  if ((props.kept ?? form) || performance.now() - opened < DOUBLE_TAP) event.preventDefault();
}
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="overlay" />
      <DialogContent class="dialog" :class="{ wide, framed }" @interact-outside="onOutside">
        <header ref="top">
          <DialogTitle as="h2">{{ title }}</DialogTitle>
          <DialogClose as-child><UiClose /></DialogClose>
        </header>
        <DialogDescription v-if="text">{{ text }}</DialogDescription>
        <slot />
        <footer v-if="$slots.actions"><slot name="actions" /></footer>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  background: rgb(0 0 0 / 50%);
}

.dialog {
  position: fixed;
  inset: auto 0 0;
  display: grid;
  gap: var(--space-4);
  max-height: 85dvh;
  padding: var(--space-6) var(--space-4) max(var(--space-6), env(safe-area-inset-bottom));
  overflow-y: auto;
  border-radius: var(--radius-md) var(--radius-md) 0 0;
  background: var(--surface-raised);
  --surface-control: var(--surface-page);
}

/* The bar of a long window has no track, which would draw square corners over the round ones, and
   stops before them. */
.dialog::-webkit-scrollbar,
.dialog :deep(*)::-webkit-scrollbar {
  width: 0.75rem;
}

.dialog::-webkit-scrollbar-track {
  margin-block: var(--radius-md);
}

.dialog::-webkit-scrollbar-thumb,
.dialog :deep(*)::-webkit-scrollbar-thumb {
  border: 0.1875rem solid transparent;
  border-radius: var(--radius-pill);
  background: var(--line-control) content-box;
}

@supports not selector(::-webkit-scrollbar) {
  .dialog,
  .dialog :deep(*) {
    scrollbar-width: thin;
    scrollbar-color: var(--line-control) transparent;
  }
}

/* A small phone on its side has no room for a frame: everything scrolls there. */
@media (height >= 30rem) {
  .dialog.framed {
    grid-template-rows: auto auto minmax(0, 1fr) auto;
    height: min(85dvh, 60rem);
    overflow: hidden;
  }
}

/* On a page, a form keeps short lines. Here, the window is the measure. */
.dialog :deep(form) {
  max-width: none;
}

header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-4);
}

/* On a phone, a question opens with its red button right under the finger. The second tap of a
   double one is not an answer: for a moment, the buttons let it through to the window. Those of a
   form too, when a window takes the place of another. */
footer,
.dialog :deep(form > .actions) {
  animation: out-of-reach var(--double-tap);
}

footer {
  display: grid;
  gap: var(--space-2);
}

@keyframes out-of-reach {
  from,
  to {
    pointer-events: none;
  }
}

@media (width >= 40rem) {
  .dialog {
    inset: 50% auto auto 50%;
    width: min(32rem, 100vw - 2 * var(--space-4));
    padding: var(--space-6);
    border-radius: var(--radius-md);
    transform: translate(-50%, -50%);
  }

  .dialog.wide {
    width: min(60rem, 100vw - 2 * var(--space-4));
  }

  footer {
    display: flex;
    flex-wrap: wrap;
    justify-content: end;
  }
}
</style>
