<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, ApiFailure, type UndrawnFile, unwrap } from '@/api/client';
import { plain } from '@/api/plain';
import type { Shown } from '@/components/ObjectViewer.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiProgress from '@/components/UiProgress.vue';
import { begin, end, interrupted } from '@/drawing';
import { formatOf, HEAVY } from '@/three/read';
import type { Source } from '@/three/worker';

/**
 * The files that nobody looked at have no picture. This page draws them all, out of sight and one
 * at a time: the server does not read geometry (docs/adr/0016). The menu of the page starts it, and
 * nothing is shown before.
 */
const emit = defineEmits<{ drawn: [] }>();
const { t } = useI18n();
const { error, run } = useAction();

/** The part that draws objects is large: it only comes once someone asks for it. */
const ObjectViewer = defineAsyncComponent(() => import('@/components/ObjectViewer.vue'));

/** Files that this browser could not read. It does not offer them again. */
const FAILED = 'slicebook.undrawable';
const MEMORY = 200;
const keyOf = ({ file_id, number }: UndrawnFile) => `${file_id} ${number}`;
const hopeless = new Set((localStorage.getItem(FAILED) ?? '').split(',').filter(Boolean));
/** A phone does not take the largest files unless someone opens them. */
const phone = window.matchMedia('(pointer: coarse)').matches;
const possible = (file: UndrawnFile) =>
  formatOf(file.name) && !hopeless.has(keyOf(file)) && !interrupted().has(keyOf(file)) && !(phone && file.size > HEAVY && !file.light);

const left = ref<UndrawnFile[]>([]);
const list = async () => {
  left.value = (await unwrap(api.GET('/api/v1/undrawn-files'))).filter(possible);
};
const able = () => !!document.createElement('canvas').getContext('webgl2');
void list().then(
  () => {
    // A browser that cannot draw has nothing to offer.
    if (left.value.length && !able()) left.value = [];
  },
  () => undefined,
);

const running = ref(false);
const drawn = ref(0);
const lost = ref<UndrawnFile[]>([]);
const total = computed(() => drawn.value + lost.value.length + left.value.length);

const file = shallowRef<UndrawnFile>();
const source = shallowRef<Source>();
const pathOf = ({ project_id, file_id, number }: UndrawnFile) => ({ project_id, file_id, number });

/** How many the menu can offer to draw. */
const missing = computed(() => (running.value ? 0 : left.value.length));
defineExpose({ missing, start });

function start(): void {
  drawn.value = 0;
  lost.value = [];
  error.value = undefined;
  running.value = true;
  next();
}
function stop(): void {
  if (file.value) end(keyOf(file.value));
  running.value = false;
  file.value = source.value = undefined;
  emit('drawn');
}
function next(): void {
  const one = left.value[0];
  const format = one && formatOf(one.name);
  if (file.value) end(keyOf(file.value));
  if (!one || !format) return stop();
  begin(keyOf(one));
  const base = `/api/v1/projects/${one.project_id}/files/${one.file_id}/versions/${one.number}`;
  file.value = one;
  source.value = {
    url: `${base}/content`,
    format,
    plate: one.plate ?? undefined,
    light: one.light ? `${base}/light?plate=${one.plate ?? 0}` : undefined,
    side: one.side,
  };
}

/** The projects around get their pictures as they come, without asking for all of them each time. */
const PACE = 3000;
let told = 0;
function tell(): void {
  if (Date.now() - told < PACE) return;
  told = Date.now();
  emit('drawn');
}

async function keep(one: UndrawnFile, object: Shown): Promise<void> {
  const sent = await run(async () => {
    // Someone may stop, or leave the page, while it is drawn.
    const made = await object.draw().catch((problem: unknown) => {
      if (file.value === one) throw problem;
    });
    if (!made || file.value !== one) return;
    const { image, scale } = made;
    try {
      await unwrap(
        api.PUT('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/picture', {
          params: { path: pathOf(one), query: { ...object.shape, scale, color: object.color, side: object.side } },
          ...plain(image),
        }),
      );
      drawn.value += 1;
      tell();
      // The work is done: nobody has to wait for the file again (docs/adr/0019).
      if (object.light && !one.light) {
        await unwrap(
          api.PUT('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/light', {
            params: { path: pathOf(one), query: { plate: one.plate ?? 0 } },
            ...plain(object.light),
          }),
        );
      }
    } catch (problem) {
      // Deleted meanwhile. Anything else would happen again with the next one.
      if (!(problem instanceof ApiFailure && problem.code === 'not_found')) throw problem;
    }
  });
  if (file.value !== one) return;
  left.value = left.value.filter((other) => other !== one);
  if (sent) next();
  else stop();
}

/** Is it the file, or the server that is out of reach? Only the first is worth going on. */
async function skip(one: UndrawnFile): Promise<void> {
  const there = await run(list);
  if (file.value !== one) return;
  if (!there) return stop();
  lost.value.push(one);
  hopeless.add(keyOf(one));
  localStorage.setItem(FAILED, [...hopeless].slice(-MEMORY).join(','));
  left.value = left.value.filter(possible);
  next();
}
onBeforeUnmount(() => {
  if (file.value) end(keyOf(file.value));
  file.value = undefined;
});
</script>

<template>
  <div v-if="running && file" class="drawing">
    <p>
      {{ t('undrawn.drawing', { name: file.name }) }}
      <span class="muted">{{ t('undrawn.position', { number: total - left.length + 1, total }) }}</span>
    </p>
    <UiButton @click="stop">{{ t('undrawn.stop') }}</UiButton>
    <UiProgress :label="t('undrawn.pictures')" :value="(total - left.length) / total" />
    <!-- Out of sight, and not for those who listen to the page. -->
    <div v-if="source" class="easel" inert aria-hidden="true">
      <ObjectViewer
        :name="file.name"
        :source="source"
        :color="file.color"
        @loaded="keep(file, $event)"
        @failed="skip(file)"
      />
    </div>
  </div>

  <UiNotice v-if="error" kind="danger" role="alert">{{ t(`errors.${error}`) }}</UiNotice>
  <p v-if="!running && drawn" role="status">{{ t('undrawn.drawn', drawn) }}</p>
  <UiNotice v-if="lost.length" kind="warning">
    {{ t('undrawn.lost', lost.length) }}
    <ul>
      <li v-for="one in lost" :key="one.file_id">
        <RouterLink :to="{ path: `/projects/${one.project_id}`, query: { file: one.file_id } }">{{ one.name }}</RouterLink>
      </li>
    </ul>
  </UiNotice>
</template>

<style scoped>
.drawing {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2) var(--space-4);
}

.drawing > [role='progressbar'] {
  grid-column: 1 / -1;
}

.drawing p {
  overflow-wrap: anywhere;
}

ul {
  margin: 0;
  padding: 0;
  list-style: none;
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
