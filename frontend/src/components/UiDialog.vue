<script setup lang="ts">
import { useTemplateRef } from 'vue';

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
  }>(),
  { text: undefined, kept: undefined },
);
const open = defineModel<boolean>('open', { default: false });
const top = useTemplateRef<HTMLElement>('top');

/** A finger slips, and what was typed or sent would be lost. The cross and Escape are meant. */
function onOutside(event: Event): void {
  if (props.kept ?? !!top.value?.parentElement?.querySelector('form')) event.preventDefault();
}
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="overlay" />
      <DialogContent class="dialog" :class="{ wide }" @interact-outside="onOutside">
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

footer {
  display: grid;
  gap: var(--space-2);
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
