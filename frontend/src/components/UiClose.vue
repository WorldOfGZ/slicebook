<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiIcon from './UiIcon.vue';

/** Puts a window or a card away. In the corner, where its text would be. */
const { t } = useI18n();
</script>

<template>
  <button type="button" :aria-label="t('common.close')"><UiIcon name="close" /></button>
</template>

<style scoped>
button {
  display: grid;
  flex: none;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  margin: calc(var(--space-3) * -1);
  border: 0;
  border-radius: var(--radius-pill);
  background: none;
  cursor: pointer;
}

button:hover {
  background: var(--surface-hover);
}
</style>
