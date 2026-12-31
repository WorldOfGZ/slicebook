<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import type { Plate, Print, Project } from '@/api/client';
import PrintResult from '@/components/PrintResult.vue';
import { useDates, useMeasures } from '@/i18n/format';

import { plateOf } from './files';
import { type Thread, threadsOf } from './tries';
import TriesDialog from './TriesDialog.vue';

/** What came of printing a version, next to what its slicer expected. */
const props = defineProps<{
  project: Project;
  /** The last one first. At least one. */
  prints: Print[];
  plates: Plate[];
}>();
const emit = defineEmits<{ see: [print: Print] }>();
const { t } = useI18n();
const { day } = useDates();
const { duration, grams, together } = useMeasures();

/** One that failed stopped early: its numbers tell nothing of what the file takes. */
const good = computed(() => props.prints.find(({ result }) => result === 'success'));
const shown = computed(() => good.value ?? props.prints[0]);
const failed = computed(() => props.prints.filter(({ result }) => result === 'failed').length);
const count = computed(() =>
  [t('prints.count', props.prints.length), failed.value && t('prints.count_failed', failed.value)]
    .filter(Boolean)
    .join(', '),
);

const plate = computed(() => shown.value && plateOf(props.plates, shown.value));
const measured = computed(() => {
  const { seconds, grams: weight } = good.value ?? {};
  return [
    props.plates.length > 1 && plate.value && t('files.plate', { number: plate.value.number }),
    seconds && duration(seconds),
    weight && grams(weight),
  ]
    .filter(Boolean)
    .join(', ');
});

/**
 * Between two numbers as people read them: 0 when both are written the same. Nothing is said then,
 * because a print that was written down by hand starts with the numbers of the file.
 */
function gap(real: number | null | undefined, expected: number | null | undefined, step: number): number {
  return real && expected ? (Math.round(real / step) - Math.round(expected / step)) * step : 0;
}
const gaps = computed(() => {
  const [real, expected] = [good.value, plate.value];
  const light = Math.max(real?.grams ?? 0, expected?.grams ?? 0) < 10;
  const time = gap(real?.seconds, expected?.seconds, 60);
  const weight = gap(real?.grams, expected?.grams, light ? 0.1 : 1);
  const beyond = (sign: 1 | -1) =>
    together([
      ...(time * sign > 0 ? [duration(time * sign)] : []),
      ...(weight * sign > 0 ? [grams(weight * sign)] : []),
    ]);
  const [more, less] = [beyond(1), beyond(-1)];
  return [more && t('prints.gap_more', { gap: more }), less && t('prints.gap_less', { gap: less })]
    .filter(Boolean)
    .join(', ');
});

/** The tries before it went well, for each plate. */
const threads = computed(() => threadsOf(props.project, props.prints));
const read = ref<Thread>();
const reading = ref(false);
function follow(thread: Thread): void {
  read.value = thread;
  reading.value = true;
}
</script>

<template>
  <div v-if="shown" class="printed">
    <span class="head">
      <PrintResult :result="shown.result" />
      <span class="muted">{{ day(shown.printed_at) }}</span>
    </span>
    <strong v-if="measured">{{ measured }}</strong>
    <span v-if="gaps" class="muted">{{ gaps }}</span>
    <span v-if="prints.length > 1" class="muted">{{ count }}</span>
    <button type="button" @click="emit('see', shown)">{{ t('prints.see', prints.length) }}</button>
    <button v-for="thread in threads" :key="thread.plate ?? 0" type="button" @click="follow(thread)">
      {{ t(thread.plate ? 'tries.link_plate' : 'tries.link', { n: thread.tries.length, number: thread.plate }) }}
    </button>
    <TriesDialog v-if="read" v-model:open="reading" :project="project" :thread="read" />
  </div>
</template>

<style scoped>
.printed {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-1);
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 0 var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
}

.muted,
button {
  font-size: var(--text-sm);
}

/* Like those of the details below */
button {
  justify-self: start;
  min-height: 1.75rem;
  padding: 0;
  border: 0;
  background: none;
  font-weight: var(--weight-strong);
  text-align: left;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
</style>
