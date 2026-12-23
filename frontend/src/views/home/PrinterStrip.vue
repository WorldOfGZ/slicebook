<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Printer, ProjectSummary } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useMeasures } from '@/i18n/format';

import ClaimDialog from './ClaimDialog.vue';

/** Printers at work, then a quiet line for the others: it says that they are followed. */
const props = defineProps<{
  printers: Printer[];
  /** Where a job may come from, when nobody recognises it. */
  projects: ProjectSummary[];
}>();
const emit = defineEmits<{ claimed: [] }>();
const { t } = useI18n();
const { duration } = useMeasures();

const waits = ({ activity }: Printer) => activity === 'idle' || activity === 'away';
const atWork = computed(() => props.printers.filter((one) => !waits(one)));
const waiting = computed(() => props.printers.filter(waits));

/** Someone says where its job comes from. */
const claimed = ref<Printer>();

const addressOf = ({ job }: Printer) =>
  job && { path: `/projects/${job.project_id}`, query: { file: job.version.file_id } };
const describe = ({ job }: Printer) =>
  job && [job.file_name, job.plate && t('files.plate', { number: job.plate })].filter(Boolean).join(', ');
const progressOf = ({ progress, left }: Printer) =>
  [
    progress !== null && t('printers.progress', { percent: Math.floor(progress * 100) }),
    left ? t('printers.left', { time: duration(left) }) : '',
  ]
    .filter(Boolean)
    .join(', ');
</script>

<template>
  <ul v-if="atWork.length" :aria-label="t('printers.at_work')">
    <li v-for="printer in atWork" :key="printer.id">
      <div class="top">
        <component :is="printer.job ? 'RouterLink' : 'div'" :to="addressOf(printer)" class="line" :class="{ alone: !printer.job }">
          <ProjectPicture v-if="printer.job" :project-id="printer.job.project_id" :object="printer.job.object" />
          <span class="text">
            <strong>{{ printer.job ? t('printers.prints', { name: printer.name, project: printer.job.project }) : t('printers.busy', { name: printer.name }) }}</strong>
            <span v-if="printer.job || printer.file" class="muted">{{ describe(printer) ?? printer.file }}</span>
            <UiStatus v-if="printer.activity !== 'printing'" kind="warning">{{ t(`printers.${printer.activity}`) }}</UiStatus>
            <span class="muted">{{ progressOf(printer) }}</span>
          </span>
        </component>
        <UiButton
          v-if="printer.unknown && projects.length"
          :aria-label="t('common.action_on', { action: t('printers.claim'), subject: printer.name })"
          @click="claimed = printer"
        >
          {{ t('printers.claim') }}
        </UiButton>
      </div>
      <UiProgress v-if="printer.progress !== null" :label="t('printers.progress_of', { name: printer.name })" :value="printer.progress" />
    </li>
  </ul>
  <ClaimDialog
    v-if="claimed"
    :key="claimed.id"
    :open="true"
    :printer="claimed"
    :projects="projects"
    @update:open="claimed = undefined"
    @claimed="emit('claimed')"
  />
  <p v-if="waiting.length" class="muted waiting">
    <span v-for="printer in waiting" :key="printer.id">{{ t(`printers.${printer.activity}`, { name: printer.name }) }}</span>
  </p>
</template>

<style scoped>
ul {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(20rem, 100%), 1fr));
  gap: var(--space-6);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: end;
  gap: var(--space-2);
  max-width: 36rem;
}

/* The button goes under the text where there is no room next to it. */
.top {
  --button-side: var(--space-4);

  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-3);
}

.line {
  display: grid;
  flex: 1 1 14rem;
  grid-template-columns: 6rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  text-decoration: none;
}

.line.alone {
  grid-template-columns: minmax(0, 1fr);
}

a.line:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.text {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.waiting {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1) var(--space-6);
  margin: 0;
}
</style>
