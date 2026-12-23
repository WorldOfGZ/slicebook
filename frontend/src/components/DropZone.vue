<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue';

/**
 * Takes the files that someone drops anywhere in the window, and says so while they hold them.
 * Without it, the browser would leave the page to open the file.
 */
const props = defineProps<{ text: string; disabled?: boolean }>();
const emit = defineEmits<{ files: [files: File[]] }>();

const over = ref(false);
let gone = 0;

/**
 * What is dragged from this page. Browsers make a file of a picture: one that moved by a few pixels
 * was taken for a new file. One that left the page meanwhile never says that it was let go.
 */
let ours: EventTarget | null = null;
const onStart = (event: DragEvent) => (ours = event.target);
const onEnd = () => (ours = null);
const refused = () => props.disabled || (ours instanceof Node && ours.isConnected);

function onDrag(event: DragEvent): void {
  if (!event.dataTransfer?.types.includes('Files')) return;
  event.preventDefault();
  if (refused()) {
    event.dataTransfer.dropEffect = 'none';
    return;
  }
  event.dataTransfer.dropEffect = 'copy';
  over.value = true;
  // This event comes all the time while files are held. "dragleave" also comes between two
  // elements of the page, and sometimes never.
  clearTimeout(gone);
  gone = window.setTimeout(() => (over.value = false), 300);
}
function onDrop(event: DragEvent): void {
  if (!event.dataTransfer?.types.includes('Files')) return;
  event.preventDefault();
  clearTimeout(gone);
  over.value = false;
  // A folder has no type, and cannot be read as a file.
  const files = [...event.dataTransfer.files].filter((file) => file.size || file.type);
  if (files.length && !refused()) emit('files', files);
}
window.addEventListener('dragstart', onStart);
window.addEventListener('dragend', onEnd);
window.addEventListener('dragover', onDrag);
window.addEventListener('drop', onDrop);
onBeforeUnmount(() => {
  clearTimeout(gone);
  window.removeEventListener('dragstart', onStart);
  window.removeEventListener('dragend', onEnd);
  window.removeEventListener('dragover', onDrag);
  window.removeEventListener('drop', onDrop);
});
</script>

<template>
  <Teleport to="body">
    <div v-if="over" class="drop"><p>{{ text }}</p></div>
  </Teleport>
</template>

<style scoped>
.drop {
  position: fixed;
  z-index: 3;
  inset: var(--space-4);
  display: grid;
  place-items: center;
  border: 3px dashed var(--text);
  border-radius: var(--radius-md);
  background: color-mix(in srgb, var(--surface-page) 88%, transparent);
  /* The files are for the window, not for this. */
  pointer-events: none;
}

p {
  padding: var(--space-4);
  font-size: var(--text-xl);
  font-weight: var(--weight-title);
  text-align: center;
  overflow-wrap: anywhere;
}
</style>
