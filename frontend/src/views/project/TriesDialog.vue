<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Print, Project } from '@/api/client';
import PrintPhotos from '@/components/PrintPhotos.vue';
import PrintResult from '@/components/PrintResult.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import { useDates } from '@/i18n/format';

import ChangeList from './ChangeList.vue';
import { type Chosen, objectOf, printed } from './files';
import SlicingChanges from './SlicingChanges.vue';
import { swapsBetween, type Thread } from './tries';

/** The tries that led to a good print, and what changed from one to the next. It never says which change did it: nobody knows. */
const props = defineProps<{ project: Project; thread: Thread }>();
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { day } = useDates();

const about = computed(() => {
  const { file, plate } = props.thread;
  return plate ? `${file}, ${t('files.plate', { number: plate })}` : file;
});
const LABELS = { model: 'sources.row', printer: 'prints.printer', filament: 'slicing.filament' } as const;
const names = (made: Chosen[]) =>
  made.map(({ file: { name }, version: { number } }) => t('files.name_version', { name, number })).join(', ');

/** What changed since the print before. Its settings, when both versions tell them. */
function since(before: Print, now: Print) {
  const swaps = swapsBetween(props.project, before, now, names).map((one) => ({ ...one, name: t(LABELS[one.subject]) }));
  const [old, own] = [printed(props.project, before), printed(props.project, now)];
  if (!old || !own || old.version === own.version) return { swaps, said: t(swaps.length ? 'tries.same_file' : 'tries.same_all') };
  const [previous, details] = [old.version.details, own.version.details];
  if (!previous?.slicing || !details?.slicing) return { swaps, said: t('tries.untold') };
  return { swaps, settings: { fileId: own.file.id, number: own.version.number, since: old.version.number, details, previous } };
}
const steps = computed(() =>
  props.thread.tries.map((print, at, all) => {
    const before = all[at - 1];
    return { print, object: objectOf(props.project, print), changed: before && since(before, print) };
  }),
);
const pictured = computed(() => steps.value.some(({ object }) => object));

/** The server reads both files of each step: the first tries of a long thread are for those who look for them. */
const FIRST = 4;
const unfolded = ref(false);
watch(open, () => (unfolded.value = false));
const folded = computed(() => !unfolded.value && steps.value.length > FIRST + 1);
const shown = computed(() => (folded.value ? steps.value.slice(-FIRST) : steps.value));
</script>

<template>
  <UiDialog v-model:open="open" :title="t('tries.title')" :text="about">
    <UiButton v-if="folded" class="unfold" @click="unfolded = true">{{ t('tries.show_all', { n: steps.length }) }}</UiButton>
    <ol>
      <li v-for="({ print, object, changed }, at) in shown" :key="print.id">
        <div v-if="changed && at" class="between">
          <h3>{{ t('tries.changed') }}</h3>
          <ChangeList :rows="changed.swaps" />
          <SlicingChanges v-if="changed.settings" v-bind="changed.settings" bare :project-id="project.id" />
          <p v-else class="muted">{{ changed.said }}</p>
        </div>
        <div class="try" :class="[print.result, { pictured }]">
          <ProjectPicture v-if="pictured" :project-id="project.id" :object="object" />
          <div class="text">
            <span class="head">
              <PrintResult :result="print.result" />
              <span class="muted">{{ day(print.printed_at) }}</span>
            </span>
            <strong>{{ t('files.version', { number: print.number }) }}</strong>
            <span v-if="print.cause">{{ t(`prints.cause_${print.cause}`) }}</span>
            <span v-if="print.notes" class="muted notes">{{ print.notes }}</span>
            <PrintPhotos :project-id="project.id" :print="print" :title="`${t(`prints.${print.result}`)}, ${day(print.printed_at)}`" />
          </div>
        </div>
      </li>
    </ol>
  </UiDialog>
</template>

<style scoped>
.unfold {
  justify-self: start;
}

ol {
  --knot: 1rem;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li,
.text,
.between {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

li {
  gap: var(--space-4);
}

.between,
.try {
  position: relative;
  margin-left: var(--space-8);
}

.between {
  gap: var(--space-2);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-page);
  font-size: var(--text-sm);
}

.try {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: center;
  gap: var(--space-4);
}

.pictured {
  grid-template-columns: 4.5rem minmax(0, 1fr);
}

/* The thread, from the middle of the first try to the middle of the last one */
.between::before,
.try::before {
  position: absolute;
  top: calc(-1 * var(--space-4));
  bottom: 0;
  left: calc(var(--knot) / 2 - 1px - var(--space-8));
  width: 2px;
  background: var(--line-control);
  content: '';
}

li:first-child .try::before {
  top: 50%;
}

li:last-child .try::before {
  bottom: 50%;
}

/* A knot at each try, in the colour of the word next to it */
.try::after {
  position: absolute;
  top: calc(50% - var(--knot) / 2);
  left: calc(-1 * var(--space-8));
  width: var(--knot);
  height: var(--knot);
  border-radius: 50%;
  background: var(--danger);
  box-shadow: 0 0 0 var(--space-1) var(--surface-raised);
  content: '';
}

.partial::after {
  background: var(--warning);
}

.success::after {
  background: var(--success);
}

.text {
  gap: var(--space-1);
}

.head {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.notes {
  white-space: pre-line;
  overflow-wrap: anywhere;
}

h3 {
  font-size: var(--text-sm);
}
</style>
