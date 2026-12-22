<script setup lang="ts" generic="T">
import { nextTick, useTemplateRef, watch } from 'vue';

/**
 * Versions side by side, the last one at the end. A picture goes next to its text when it has the
 * class `drawing`.
 */
const props = defineProps<{
  label: string;
  items: readonly T[];
  keyOf: (item: T) => string | number;
  current?: string | number;
}>();
const emit = defineEmits<{ select: [item: T] }>();
defineSlots<{ default(props: { item: T }): unknown }>();
const list = useTemplateRef<HTMLElement>('list');

/** Bring the version shown into view, without moving the page. */
async function reveal(): Promise<void> {
  await nextTick();
  const shown = list.value?.querySelector<HTMLElement>('[aria-current]');
  if (shown && list.value) list.value.scrollLeft = shown.offsetLeft;
}
watch(() => [props.label, props.current, props.items.length], reveal, { immediate: true });
</script>

<template>
  <ol ref="list" :aria-label="label">
    <li v-for="item in items" :key="keyOf(item)">
      <button type="button" :aria-current="keyOf(item) === current || undefined" @click="emit('select', item)">
        <slot :item="item" />
      </button>
    </li>
  </ol>
</template>

<style scoped>
ol {
  position: relative;
  display: grid;
  grid-auto-columns: minmax(min(12rem, 60vw), 1fr);
  grid-auto-flow: column;
  gap: var(--space-6);
  margin-block: 0;
  overflow-x: auto;
  background: var(--band, var(--surface-raised));
  list-style: none;
}

button {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  width: 100%;
  height: 100%;
  min-height: 6rem;
  padding: var(--space-4) 0;
  border: 0;
  border-top: 4px solid transparent;
  background: none;
  text-align: left;
  cursor: pointer;
}

button:focus-visible {
  outline-offset: -2px;
}

button:hover :slotted(strong) {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

button[aria-current] {
  border-top-color: var(--action);
}

button > :slotted(.muted) {
  font-size: var(--text-sm);
}

/* The picture next to the text where there is room, as on a contact sheet */
@media (width >= 64rem) {
  button:has(.drawing) {
    grid-template-columns: 8rem minmax(0, 1fr);
    grid-template-rows: auto auto 1fr;
    column-gap: var(--space-4);
  }
}
</style>
