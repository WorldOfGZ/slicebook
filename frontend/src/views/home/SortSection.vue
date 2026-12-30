<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, type Place, type ProjectSummary, unwrap, type WaitingFile } from '@/api/client';
import { plain } from '@/api/plain';
import type { Shown } from '@/components/ObjectViewer.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSection from '@/components/UiSection.vue';
import { begin, end, interrupted } from '@/drawing';
import { canSendAgain, useWaiting } from '@/stores/waiting';
import { formatOf, HEAVY } from '@/three/read';

import SortRow from './SortRow.vue';

/** Files that have no project yet. There is nothing here when none waits. */
defineProps<{ projects: ProjectSummary[] }>();
const emit = defineEmits<{ sorted: [] }>();
const { t } = useI18n();
const waiting = useWaiting();

/** The part that draws objects is large: it only comes when a file has no picture. */
const ObjectViewer = defineAsyncComponent(() => import('@/components/ObjectViewer.vue'));

/** What was sorted stays on its line, with where it went, until someone leaves the page. */
const done = ref(new Map<string, { file: WaitingFile; place: Place }>());
const rows = computed(() => {
  const all = [...waiting.files, ...[...done.value.values()].map(({ file }) => file)];
  const each = new Map(all.map((file) => [file.id, file]));
  return [...each.values()].sort((a, b) => b.id.localeCompare(a.id));
});

/** The rest of the page matters too. */
const SHOWN = 3;
const whole = ref(false);
const shown = computed(() => (whole.value ? rows.value : rows.value.slice(0, SHOWN)));
const hidden = computed(() => rows.value.length - shown.value.length);

const lines = ref<InstanceType<typeof SortRow>[]>([]);
const sortable = computed(() => lines.value.filter((line) => line.ready).length);
const sorting = ref(false);

function sorted(file: WaitingFile, place: Place): void {
  done.value.set(file.id, { file, place });
  waiting.forget(file);
  if (!sorting.value) void after();
}
/** The names that are in the projects now may lead the others somewhere else. */
async function after(): Promise<void> {
  emit('sorted');
  await waiting.load();
}

/** One after the other. Files that would start projects of the same title share one. */
async function sortAll(): Promise<void> {
  sorting.value = true;
  const made = new Map<string, string>();
  for (const line of [...lines.value]) {
    const title = line.starts;
    const place = await line.sort(title && made.get(title));
    if (title && place) made.set(title, place.project_id);
  }
  sorting.value = false;
  await after();
}

/** The server reads sliced files in the background: look again until it is done. */
const PACE = 1500;
let next = 0;
watch(
  () => waiting.files,
  (now) => {
    clearTimeout(next);
    if (now.some(({ analysis }) => analysis === 'pending')) next = window.setTimeout(waiting.load, PACE);
  },
  { immediate: true },
);
/** Another device, or a program, may have sent something meanwhile. */
const look = () => {
  if (!document.hidden) void waiting.load();
};
look();
document.addEventListener('visibilitychange', look);
onBeforeUnmount(() => {
  clearTimeout(next);
  document.removeEventListener('visibilitychange', look);
  // It was read. What can be sent again stays.
  waiting.lost = waiting.lost.filter(canSendAgain);
});

/**
 * An object gets its picture here, out of sight, one at a time: the server does not read geometry
 * (docs/adr/0016). Not the largest: they would take the network of a phone.
 */
const tried = ref(new Set<string>(interrupted()));
const naked = computed(() =>
  waiting.files.filter(
    ({ id, name, size, picture, plate, analysis }) =>
      !picture && !plate && !['pending', 'away'].includes(analysis) && size <= HEAVY && formatOf(name) && !tried.value.has(id),
  ),
);
/** The one being drawn is not left halfway when another file arrives. */
const model = shallowRef<WaitingFile>();
watch(
  naked,
  (all) => {
    model.value = all.find(({ id }) => id === model.value?.id) ?? all[0];
  },
  { immediate: true },
);
const source = shallowRef<{ url: string; format: NonNullable<ReturnType<typeof formatOf>> }>();
watch(
  () => model.value?.id,
  (id, before) => {
    if (before) end(before);
    if (id) begin(id);
    const format = model.value && formatOf(model.value.name);
    source.value = model.value && format && { url: `/api/v1/waiting/${model.value.id}/content`, format };
  },
  { immediate: true },
);
onBeforeUnmount(() => model.value && end(model.value.id));
async function draw({ id }: WaitingFile, object: Shown): Promise<void> {
  try {
    const { image, scale } = await object.draw();
    const kept = await unwrap(
      api.PUT('/api/v1/waiting/{waiting_id}/picture', {
        params: {
          path: { waiting_id: id },
          query: { ...object.shape, scale, color: object.color, side: object.side },
        },
        ...plain(image),
      }),
    );
    waiting.put(kept);
  } catch {
    // The empty plate stays. Its project will draw it.
  }
  tried.value.add(id);
}
</script>

<template>
  <UiSection v-if="rows.length || waiting.sending || waiting.lost.length" class="sort" :title="t('waiting.title')">
    <template #action>
      <!-- Nobody sorts what they do not see. -->
      <UiButton v-if="!hidden && (sortable > 1 || sorting)" :busy="sorting" @click="sortAll">
        {{ t('waiting.sort_all') }}
      </UiButton>
    </template>

    <div v-if="waiting.sending" class="sending">
      <p role="status">{{ t('waiting.sending', waiting.sending) }}</p>
      <UiButton @click="waiting.stop">{{ t('files.stop') }}</UiButton>
      <UiProgress :label="t('files.sending')" :value="waiting.share" />
    </div>
    <UiNotice v-for="{ file, code } in waiting.lost" :key="file.name" kind="danger" role="alert">
      {{ t('waiting.lost', { name: file.name, reason: t(`errors.${code}`) }) }}
    </UiNotice>
    <UiButton v-if="waiting.lost.some(canSendAgain)" class="again" @click="waiting.sendAgain">
      {{ t('common.retry') }}
    </UiButton>

    <ul v-if="rows.length">
      <SortRow
        v-for="file in shown"
        :key="file.id"
        ref="lines"
        :file="file"
        :projects="projects"
        :done="done.get(file.id)?.place"
        @sorted="sorted(file, $event)"
        @removed="waiting.forget(file)"
      />
    </ul>
    <UiButton v-if="hidden" class="again" @click="whole = true">{{ t('waiting.more', hidden) }}</UiButton>

    <!-- Out of sight, and not for those who listen to the page. -->
    <div v-if="model && source" class="easel" inert aria-hidden="true">
      <ObjectViewer
        :key="model.id"
        :name="model.name"
        :source="source"
        @loaded="draw(model, $event)"
        @failed="tried.add(model.id)"
      />
    </div>
  </UiSection>
</template>

<style scoped>
.sort {
  position: relative;
  container-type: inline-size;
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.sending {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2);
}

.sending > :last-child {
  grid-column: 1 / -1;
}

.again {
  justify-self: start;
}

.easel {
  position: absolute;
  z-index: -1;
  width: 20rem;
  height: 15rem;
  overflow: hidden;
  opacity: 0;
  pointer-events: none;
}
</style>
