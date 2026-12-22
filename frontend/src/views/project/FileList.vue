<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Project, ProjectFile } from '@/api/client';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiMenu from '@/components/UiMenu.vue';
import { useSizes } from '@/i18n/format';

/**
 * All the files of a project, always in the same order. The list keeps its size whatever it holds:
 * it scrolls on a computer, and unfolds on a phone.
 */
const props = defineProps<{ project: Project; current?: string; editable: boolean }>();
const emit = defineEmits<{
  select: [file: ProjectFile];
  act: [file: ProjectFile, task: 'file' | 'delete_file'];
  add: [];
}>();
const { t } = useI18n();
const size = useSizes();

/** On a phone, where a list that scrolls inside a page is a trap for the finger. */
const FIRST = 5;
const unfolded = ref(false);
const folded = computed(() => !unfolded.value && props.project.files.length > FIRST + 1);

const describe = ({ role, versions }: ProjectFile) =>
  [
    t(`files.role_${role}`),
    t('files.short_version', { number: versions.at(-1)?.number }),
    size(versions.at(-1)?.size ?? 0),
  ].join(', ');

/** What the current version holds, when the file says it: those of a slicer do. */
function labels({ versions }: ProjectFile): string[] {
  const plates = versions.at(-1)?.details?.plates ?? [];
  const objects = plates.reduce((sum, plate) => sum + plate.objects.length, 0);
  if (!objects && plates.length < 2) return [];
  return [
    t('files.plates_count', plates.length),
    ...(objects ? [t('files.objects_count', objects)] : []),
  ];
}

const menuOf = (file: ProjectFile) => [
  { label: t('files.edit'), act: () => emit('act', file, 'file') },
  { label: t('files.delete'), danger: true, act: () => emit('act', file, 'delete_file') },
];

const list = useTemplateRef<HTMLElement>('list');
/** The file of a link, or of a search, may be far down. One that is in sight does not move. */
function reveal(): void {
  const shown = list.value?.querySelector<HTMLElement>('[aria-current]');
  if (!list.value || !shown) return;
  const { scrollTop, clientHeight } = list.value;
  const inSight = shown.offsetTop >= scrollTop && shown.offsetTop + shown.offsetHeight <= scrollTop + clientHeight;
  if (!inSight) list.value.scrollTop = shown.offsetTop - clientHeight / 2;
}
onMounted(reveal);
watch(() => props.current, reveal, { flush: 'post' });
</script>

<template>
  <section :aria-label="t('files.all')">
    <h2>{{ t('files.count', project.files.length) }}</h2>
    <ul ref="list" :class="{ folded }">
      <li v-for="file in project.files" :key="file.id">
        <button type="button" class="file" :aria-current="file.id === current || undefined" @click="emit('select', file)">
          <strong><FileName :name="file.name" /></strong>
          <span class="about">
            <span class="muted">{{ describe(file) }}</span>
            <span v-for="label in labels(file)" :key="label" class="label">{{ label }}</span>
          </span>
        </button>
        <UiMenu v-if="editable" :label="t('files.more', { name: file.name })" :items="menuOf(file)" />
      </li>
    </ul>
    <UiButton v-if="folded" class="unfold" @click="unfolded = true">
      {{ t('files.show_all', { n: project.files.length }) }}
    </UiButton>
    <UiButton v-if="editable" class="add" @click="emit('add')">{{ t('files.add') }}</UiButton>
  </section>
</template>

<style scoped>
section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-2);
  min-width: 0;
}

h2 {
  font-size: var(--text-md);
}

ul {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
  margin: 0 calc(var(--space-3) * -1);
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  align-items: center;
}

.file {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  flex: 1;
  min-width: 0;
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

.about {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--space-1);
}

.about .muted {
  margin-right: var(--space-1);
}

/* Outlined and square, unlike tags, which lead somewhere */
.label {
  padding: 0 var(--space-2);
  border: 1px solid var(--line-control);
  border-radius: calc(var(--radius-sm) / 2);
  color: var(--text-muted);
  font-size: var(--text-xs);
}

ul :deep(button:focus-visible) {
  outline-offset: -2px;
}

.file:hover {
  background: var(--surface-hover);
}

.file[aria-current] {
  box-shadow: inset 4px 0 0 var(--action);
}

strong {
  min-width: 0;
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.add {
  justify-self: start;
}

@media (width < 64rem) {
  .folded li:nth-child(n + 6) {
    display: none;
  }
}

@media (width >= 64rem) {
  .unfold {
    display: none;
  }

  ul {
    max-height: min(24rem, 40dvh);
    overflow-y: auto;
    overscroll-behavior: contain;
    scrollbar-width: thin;
  }
}
</style>
