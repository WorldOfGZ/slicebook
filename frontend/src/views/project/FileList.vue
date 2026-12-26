<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import type { Project, ProjectFile } from '@/api/client';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiSelect from '@/components/UiSelect.vue';
import { useSizes } from '@/i18n/format';

import { currentOf } from './files';
import SizeLink from './SizeLink.vue';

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

const ROLES = ['source', 'mesh', 'sliced', 'other'] as const;
type Shown = 'all' | (typeof ROLES)[number];
const has = (role: Shown) => props.project.files.filter((file) => file.role === role).length;
const roles = computed(() => ROLES.filter(has));
const wanted = ref<Shown>('all');
/** The last file of a role may be deleted, or get another one, while only this role is shown. */
const role = computed({
  get: () => (roles.value.length > 1 && has(wanted.value) ? wanted.value : 'all'),
  set: (value) => (wanted.value = value),
});
const options = computed(() => [
  { value: 'all' as const, label: t('files.shown_all') },
  ...roles.value.map((value) => ({
    value,
    label: t('files.shown_role', { role: t(`files.role_${value}`), n: has(value) }),
  })),
]);
const shown = computed(() =>
  props.project.files.filter((file) => role.value === 'all' || file.role === role.value),
);

/** On a phone, where a list that scrolls inside a page is a trap for the finger. */
const FIRST = 5;
const unfolded = ref(false);
const folded = computed(() => !unfolded.value && shown.value.length > FIRST + 1);

const ICONS = { source: 'source', mesh: 'projects', sliced: 'sliced', other: 'document' } as const;

/** The version that opens. */
const describe = (file: ProjectFile) =>
  [t('files.short_version', { number: currentOf(file)?.number }), size(currentOf(file)?.size ?? 0)].join(', ');

/** What this version holds, when the file says it: those of a slicer do. */
function labels(file: ProjectFile): string[] {
  const plates = currentOf(file)?.details?.plates ?? [];
  const objects = plates.reduce((sum, plate) => sum + plate.objects.length, 0);
  if (!objects && plates.length < 2) return counted(file);
  return [
    t('files.plates_count', plates.length),
    ...(objects ? [t('files.objects_count', objects)] : []),
    ...counted(file),
  ];
}

/** How many of it an object takes, or how many objects it makes, when it is not simply one. */
function counted({ quantity, yields }: ProjectFile): string[] {
  if (yields > 1) return [t('files.makes', { n: yields })];
  if (quantity === 1) return [];
  return [quantity ? t('files.times', { n: quantity }) : t('files.no_part')];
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
watch(
  () => props.current,
  (current) => {
    // Just sent, or opened from elsewhere: what is on screen is never missing from the list.
    if (!shown.value.some(({ id }) => id === current)) role.value = 'all';
  },
);
watch([() => props.current, role], reveal, { flush: 'post' });
</script>

<template>
  <section :aria-label="t('files.all')">
    <div class="head">
      <I18nT keypath="files.count_size" tag="h2" scope="global">
        <template #count>{{ t('files.count', project.files.length) }}</template>
        <template #size><SizeLink :size="project.size" /></template>
      </I18nT>
      <UiSelect
        v-if="roles.length > 1"
        v-model="role"
        class="filter"
        :label="t('files.shown')"
        :options="options"
        icon="filter"
      />
    </div>
    <ul ref="list" :class="{ folded }">
      <li v-for="file in shown" :key="file.id">
        <button type="button" class="file" :aria-current="file.id === current || undefined" @click="emit('select', file)">
          <UiIcon :name="ICONS[file.role]" />
          <strong><FileName :name="file.name" /></strong>
          <span class="about">
            <span class="label role">{{ t(`files.role_${file.role}`) }}</span>
            <span class="muted">{{ describe(file) }}</span>
            <span v-for="label in labels(file)" :key="label" class="label">{{ label }}</span>
          </span>
        </button>
        <UiMenu v-if="editable" :label="t('files.more', { name: file.name })" :items="menuOf(file)" />
      </li>
    </ul>
    <UiButton v-if="folded" class="unfold" @click="unfolded = true">
      {{ t('files.show_all', { n: shown.length }) }}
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

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 var(--space-4);
}

/* Easy to touch, and yet no higher than the title: the versions stay in sight. */
.filter {
  margin-block: calc((var(--touch) - 1lh) / -2);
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
  grid-template-columns: auto minmax(0, 1fr);
  gap: var(--space-1) var(--space-3);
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

.file .icon {
  grid-row: span 2;
  align-self: start;
  width: 1.375rem;
  height: 1.375rem;
  stroke-width: 1.3;
}

.about {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-1);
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

/* Filled, because it says what the file is, and the others what it holds */
.role {
  border-color: var(--text);
  background: var(--text);
  color: var(--surface-page);
  font-weight: var(--weight-strong);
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
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-xs);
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
