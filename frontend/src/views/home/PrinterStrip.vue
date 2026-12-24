<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Printer } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useMeasures } from '@/i18n/format';

/** Printers at work, then a quiet line for the others: it says that they are followed. */
const props = defineProps<{
  printers: Printer[];
  /** Whether someone may say where a job comes from, when nobody recognises it. */
  claimable: boolean;
}>();
defineEmits<{ claim: [printer: Printer] }>();
const { t } = useI18n();
const { duration } = useMeasures();

const waits = ({ activity }: Printer) => activity === 'idle' || activity === 'away';
const atWork = computed(() => props.printers.filter((one) => !waits(one)));
const waiting = computed(() => props.printers.filter(waits));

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
          </span>
          <span class="muted far">{{ progressOf(printer) }}</span>
        </component>
        <UiButton
          v-if="printer.unknown && claimable"
          :aria-label="t('common.action_on', { action: t('printers.claim'), subject: printer.name })"
          @click="$emit('claim', printer)"
        >
          {{ t('printers.claim') }}
        </UiButton>
      </div>
      <UiProgress v-if="printer.progress !== null" :label="t('printers.progress_of', { name: printer.name })" :value="printer.progress" />
    </li>
  </ul>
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
  container-type: inline-size;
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
  column-gap: var(--space-3);
  text-decoration: none;
}

/* How far it is comes under the text, or at the end of the line where there is room. */
.line > :first-child:not(.text) {
  grid-row: 1 / span 2;
}

.text {
  align-self: end;
}

.far {
  grid-column: 2;
  align-self: start;
}

.line.alone {
  grid-template-columns: minmax(0, 1fr);
}

.alone .far {
  grid-column: 1;
}

@container (width >= 44rem) {
  .line {
    grid-template-columns: 6rem minmax(0, 1fr) auto;
  }

  .line.alone {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .line > * {
    grid-row: 1;
    align-self: center;
  }

  .far,
  .alone .far {
    grid-column: -2;
  }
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

/* On a computer it closes the page: only the printers at work have a line above the lists. */
@media (width >= 64rem) {
  /* Like the two lists below. */
  ul {
    column-gap: var(--space-12);
  }

  .waiting {
    order: 1;
  }
}

/* Four of them need more room than that: two on each line, and not one that is left alone. */
@media (64rem <= width < 94rem) {
  ul:has(> :nth-child(4):last-child) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
