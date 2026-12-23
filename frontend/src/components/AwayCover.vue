<script setup lang="ts">
import { onBeforeUnmount, onMounted, useId, useTemplateRef } from 'vue';

import AwayPage from './AwayPage.vue';

/**
 * Hides the page and its windows while Slicebook cannot be reached. They stay there, under it: what
 * someone was typing or sending is not lost.
 */
const cover = useTemplateRef('cover');
const title = useId();

const show = () => cover.value?.showModal();
onMounted(show);
// The browser then gives the focus back to where it was.
onBeforeUnmount(() => cover.value?.close());
/** Some browsers close it after a second Escape, whatever the page says. */
const stay = () => cover.value?.isConnected && show();
</script>

<template>
  <!-- Out of the application, which an open window hides from screen readers. The window would also
       take a click or the focus out of it for a wish to close. -->
  <Teleport to="body">
    <dialog
      ref="cover"
      :aria-labelledby="title"
      @cancel.prevent
      @close="stay"
      @keydown.stop
      @pointerdown.stop
      @focusin.stop
    >
      <AwayPage :title-id="title" />
    </dialog>
  </Teleport>
</template>

<style scoped>
dialog {
  position: fixed;
  inset: 0;
  width: 100%;
  max-width: none;
  height: 100%;
  max-height: none;
  padding: 0;
  border: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  background: var(--surface-page);
  color: var(--text);
  /* An open window takes the clicks away from everything else. */
  pointer-events: auto;
}
</style>
