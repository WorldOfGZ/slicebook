<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type PrinterMemory, type Project, type RememberedJob, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates, useMeasures } from '@/i18n/format';

import { find } from './files';

/** The last jobs of the printers, read from them when someone asks, to fill in a print. */
const props = defineProps<{ project: Project }>();
const emit = defineEmits<{ take: [job: RememberedJob] }>();
const { t } = useI18n();
const { moment } = useDates();
const { duration, grams } = useMeasures();
const { busy, error, run } = useAction();

/** The one that people look for is nearly always among the last ones. */
const FIRST = 4;
const found = ref<PrinterMemory>();
const every = ref(false);
const taken = ref<RememberedJob>();
const jobs = computed(() => found.value?.jobs.slice(0, every.value ? undefined : FIRST) ?? []);

async function ask(): Promise<void> {
  if (found.value) {
    found.value = undefined;
    return;
  }
  every.value = false;
  const params = { path: { project_id: props.project.id } };
  await run(async () => {
    found.value = await unwrap(api.GET('/api/v1/projects/{project_id}/printer-jobs', { params }));
  });
}

const button = useTemplateRef<InstanceType<typeof UiButton>>('button');
async function take(job: RememberedJob): Promise<void> {
  taken.value = job;
  found.value = undefined;
  emit('take', job);
  // What had the focus is gone.
  await nextTick();
  (button.value?.$el as HTMLElement | undefined)?.focus();
}

/** Its name on the printer is for administrators. The others know the files of this project. */
const nameOf = ({ file, version }: RememberedJob) =>
  file ?? (version && find(props.project, version.file_id, version.number)?.file.name);
const describe = ({ printer, seconds, grams: weight }: RememberedJob) =>
  [printer, seconds && duration(seconds), weight && grams(weight)].filter(Boolean).join(', ');
</script>

<template>
  <UiButton ref="button" :busy="busy" :aria-expanded="!!found" @click="ask">{{ t('printers.fill') }}</UiButton>
  <div v-if="found || taken || error" class="memory" role="status">
    <p v-if="error" class="error">{{ t(`errors.${error}`) }}</p>
    <p v-else-if="taken && !found" class="muted">{{ t('printers.filled', { date: moment(taken.printed_at) }) }}</p>
    <template v-if="found">
      <p v-for="name in found.away" :key="name" class="muted">{{ t('printers.away', { name }) }}</p>
      <p v-if="!jobs.length && !found.away.length" class="muted">{{ t('printers.nothing_left') }}</p>
    </template>
  </div>
  <div v-if="jobs.length" class="memory">
    <ul :aria-label="t('printers.last_jobs')">
      <li v-for="job in jobs" :key="job.printer + job.printed_at">
        <button type="button" @click="take(job)">
          <span class="head">
            <UiStatus :kind="job.result === 'success' ? 'success' : 'danger'">
              {{ t(`printers.ended_${job.result === 'success' ? 'well' : 'badly'}`) }}
            </UiStatus>
            <span class="muted">{{ moment(job.printed_at) }}</span>
          </span>
          <strong>{{ nameOf(job) ?? describe(job) }}</strong>
          <span v-if="nameOf(job)" class="muted">{{ describe(job) }}</span>
        </button>
      </li>
    </ul>
    <UiButton v-if="found && found.jobs.length > jobs.length" @click="every = true">{{ t('printers.older') }}</UiButton>
  </div>
</template>

<style scoped>
/* A line of its own, under the buttons that it is with */
.memory {
  display: grid;
  flex: 1 0 100%;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: var(--space-2);
  min-width: 0;
}

ul {
  width: 100%;
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  border-top: 1px solid var(--line);
}

li button {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  width: 100%;
  min-height: var(--touch);
  padding: var(--space-2) 0;
  border: 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

li button:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.head {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
  overflow-wrap: anywhere;
}

.muted {
  font-size: var(--text-sm);
}

.error {
  color: var(--danger);
  font-weight: var(--weight-strong);
}
</style>
