<script setup lang="ts">
import { PopoverContent, PopoverPortal, PopoverRoot, PopoverTrigger } from 'reka-ui';
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import UiIcon from './UiIcon.vue';

/**
 * A discreet help button. It opens on hover with a mouse, and on tap or with the keyboard
 * everywhere. The text is the `help.<topic>` key of the language files, or `text` when it comes
 * from elsewhere.
 */
defineProps<{ topic?: string; text?: string; subject: string }>();
const { t } = useI18n();

const open = ref(false);
/** Opened by a click: it then stays open when the mouse leaves. */
let pinned = false;
/** Whether the change under way comes from the button, or from Escape or a click elsewhere. */
let byButton = false;

function onHover(event: PointerEvent, entering: boolean): void {
  if (event.pointerType === 'mouse' && !pinned) open.value = entering;
}

function onToggle(): void {
  // A click on a tip already open by hover keeps it open. Anything else closes it.
  pinned = byButton && !pinned;
  byButton = false;
  open.value = pinned;
}
</script>

<template>
  <PopoverRoot :open="open" @update:open="onToggle">
    <PopoverTrigger
      class="trigger"
      :aria-label="t('common.help', { subject })"
      @pointerenter="onHover($event, true)"
      @pointerleave="onHover($event, false)"
      @click.capture="byButton = true"
    >
      <UiIcon name="help" />
    </PopoverTrigger>
    <PopoverPortal>
      <PopoverContent
        side="top"
        :side-offset="4"
        :collision-padding="16"
        :aria-label="subject"
        @open-auto-focus.prevent
      >
        <!-- Styles need an element of this file: the library loads its own later, without them. -->
        <div class="tip">{{ text ?? t(`help.${topic}`) }}</div>
      </PopoverContent>
    </PopoverPortal>
  </PopoverRoot>
</template>

<style scoped>
.trigger {
  position: relative;
  flex: none;
  display: inline-grid;
  place-items: center;
  width: 1.25rem;
  height: 1.25rem;
  padding: 0;
  border: 1px solid var(--line-control);
  border-radius: 50%;
  background: none;
  color: var(--text-muted);
  font-size: var(--text-sm);
  cursor: pointer;
}

/* The icon stays small; the area that reacts to a finger does not. */
.trigger::after {
  position: absolute;
  inset: 50% auto auto 50%;
  width: var(--touch);
  height: var(--touch);
  transform: translate(-50%, -50%);
  content: '';
}

.trigger:hover {
  color: var(--text);
}

.tip {
  max-width: 18rem;
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
  font-size: var(--text-sm);
}
</style>
