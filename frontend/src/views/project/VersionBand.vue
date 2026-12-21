<script setup lang="ts">
import { computed, nextTick, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ProjectFile } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import { useDates } from '@/i18n/format';

import { pictureOf } from './files';

/** The versions of a file side by side, the last one at the end. */
const props = defineProps<{ projectId: string; file: ProjectFile; current: number }>();
const emit = defineEmits<{ select: [number: number] }>();
const { t } = useI18n();
const { day } = useDates();
const list = useTemplateRef<HTMLElement>('list');

/** All versions, or none, so that their texts stay aligned. */
const drawn = computed(() => props.file.versions.some((version) => pictureOf({ file: props.file, version })));

/** Bring the version shown into view, without moving the page. */
async function reveal(): Promise<void> {
  await nextTick();
  const shown = list.value?.querySelector<HTMLElement>('[aria-current]');
  if (shown && list.value) list.value.scrollLeft = shown.offsetLeft;
}
watch(() => [props.file.id, props.current, props.file.versions.length], reveal, { immediate: true });
</script>

<template>
  <ol ref="list" :aria-label="t('files.versions_of', { name: file.name })">
    <li v-for="version in file.versions" :key="version.number">
      <button
        type="button"
        :aria-current="version.number === current || undefined"
        @click="emit('select', version.number)"
      >
        <ProjectPicture
          v-if="drawn"
          class="drawing"
          :project-id="projectId"
          :object="pictureOf({ file, version })"
        />
        <strong>{{ t('files.version', { number: version.number }) }}</strong>
        <span v-if="version.comment" class="comment">{{ version.comment }}</span>
        <span class="muted">{{ day(version.created_at) }}</span>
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
  background: var(--surface-raised);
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

button:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

button[aria-current] {
  border-top-color: var(--action);
}

.drawing {
  width: 7rem;
}

.comment {
  display: -webkit-box;
  overflow: hidden;
  font-size: var(--text-sm);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.muted {
  font-size: var(--text-sm);
}

/* The picture next to the text where there is room, as on a contact sheet */
@media (width >= 64rem) {
  button:has(.drawing) {
    grid-template-columns: 8rem minmax(0, 1fr);
    grid-template-rows: auto auto 1fr;
    column-gap: var(--space-4);
  }

  .drawing {
    grid-row: 1 / -1;
    width: 8rem;
  }
}
</style>
