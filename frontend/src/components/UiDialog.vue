<script setup lang="ts">
import {
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogOverlay,
  DialogPortal,
  DialogRoot,
  DialogTitle,
} from 'reka-ui';
import { useI18n } from 'vue-i18n';

import UiIcon from './UiIcon.vue';

/** A modal window. It opens from the bottom of the screen on a phone. */
defineProps<{
  title: string;
  text?: string;
  /** For something to read, rather than a form. */
  wide?: boolean;
}>();
const open = defineModel<boolean>('open', { default: false });
const { t } = useI18n();
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="overlay" />
      <DialogContent class="dialog" :class="{ wide }">
        <header>
          <DialogTitle as="h2">{{ title }}</DialogTitle>
          <DialogClose class="close" :aria-label="t('common.close')"><UiIcon name="close" /></DialogClose>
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

header {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-4);
}

.close {
  display: grid;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  margin: calc(var(--space-3) * -1);
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  cursor: pointer;
}

.close:hover {
  background: var(--surface-hover);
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
