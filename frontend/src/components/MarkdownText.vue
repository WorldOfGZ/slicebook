<script setup lang="ts">
import { onMounted, useTemplateRef, watch } from 'vue';

/** A note written in Markdown. The code that reads it is only loaded when there is one. */
const props = defineProps<{ text: string }>();
const place = useTemplateRef<HTMLElement>('place');

async function show(): Promise<void> {
  const { render } = await import('@/markdown');
  place.value?.replaceChildren(render(props.text));
}
onMounted(show);
watch(() => props.text, show);
</script>

<template>
  <div ref="place" class="markdown" />
</template>

<style scoped>
.markdown {
  display: grid;
  gap: var(--space-3);
  min-width: 0;
  max-width: 44rem;
}

.markdown :deep(:is(h4, h5, h6, p, ul, ol, pre, blockquote)) {
  margin: 0;
}

.markdown :deep(:is(h4, h5, h6)) {
  font-size: var(--text-md);
  font-weight: var(--weight-title);
}

.markdown :deep(:is(ul, ol)) {
  padding-left: var(--space-6);
}

.markdown :deep(:is(pre, table)) {
  display: block;
  overflow-x: auto;
}

.markdown :deep(:is(pre, code)) {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}

.markdown :deep(pre) {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--surface-raised);
}

.markdown :deep(blockquote) {
  padding-left: var(--space-3);
  border-left: 2px solid var(--line-control);
  color: var(--text-muted);
}

.markdown :deep(:is(td, th)) {
  padding: var(--space-1) var(--space-3) var(--space-1) 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
}
</style>
