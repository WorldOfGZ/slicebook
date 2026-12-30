<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Place, type ProjectFile, type ProjectSummary, unwrap, type WaitingFile } from '@/api/client';
import { patiently } from '@/api/upload';
import FileName from '@/components/FileName.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates, useSizes } from '@/i18n/format';
import { destinations } from '@/views/project/names';

import { keyOf, likely, NEW, NOWHERE, toSend } from './places';

/** A file without a project, with where its name leads. Once it is sorted, the line says where it went. */
const props = defineProps<{
  file: WaitingFile;
  /** Where someone may put it. */
  projects: ProjectSummary[];
  done?: Place;
}>();
const emit = defineEmits<{ sorted: [place: Place]; removed: [] }>();
const { t } = useI18n();
const { moment } = useDates();
const size = useSizes();
const { busy, error, run } = useAction();

const choice = ref(likely(props.file));
/** Someone chose: what comes from the server afterwards does not change it. */
let chosen = false;
watch(
  () => likely(props.file),
  (now) => {
    if (!chosen) choice.value = now;
  },
);

const options = computed(() => {
  const { places, title } = props.file;
  return [
    ...(likely(props.file) === NOWHERE ? [{ value: NOWHERE, label: t('waiting.nowhere') }] : []),
    ...places.map((place) => ({
      value: keyOf(place),
      label: t(`waiting.${place.file_id ? 'as_version' : 'in_project'}${place.mine ? '' : '_theirs'}`, { ...place }),
    })),
    { value: NEW, label: t('waiting.new_project', { title }) },
    ...props.projects
      .filter(({ id }) => !places.some((place) => keyOf(place) === id))
      .map(({ id, title: label }) => ({ value: id, label, group: t('waiting.projects') })),
  ];
});

/** In a project that someone picked, it can also be a version of a file whose name says nothing. */
const inside = ref<ProjectFile[]>([]);
const becomes = ref('');
const fates = computed(() => {
  const { files, same } = destinations(props.file.name, inside.value);
  const versions = files.map(({ id, name }) => ({ value: id, label: t('files.becomes_version', { name }) }));
  return same ? versions : [{ value: '', label: t('files.becomes_file') }, ...versions];
});
async function choose(next: string): Promise<void> {
  chosen = true;
  choice.value = next;
  inside.value = [];
  becomes.value = '';
  const { project_id, file_id } = toSend(next);
  if (!project_id || file_id) return;
  await run(async () => {
    const { files } = await unwrap(api.GET('/api/v1/projects/{project_id}', { params: { path: { project_id } } }));
    if (choice.value !== next) return;
    inside.value = files;
    becomes.value = destinations(props.file.name, files).likely?.id ?? '';
  });
}

/** Sort it, in a project that has just been made for another file if they have the same title. */
async function sort(made?: string): Promise<Place | undefined> {
  if (props.done || busy.value || !ready.value) return undefined;
  const body = toSend(choice.value);
  if (becomes.value) body.file_id = becomes.value;
  if (choice.value === NEW && made) body.project_id = made;
  const params = { path: { waiting_id: props.file.id } };
  let place: Place | undefined;
  await run(async () => {
    place = await patiently(() => unwrap(api.POST('/api/v1/waiting/{waiting_id}/sort', { params, body })));
  });
  if (place) emit('sorted', place);
  return place;
}
const ready = computed(() => !props.file.known && choice.value !== NOWHERE);
/** The title of the project that it would start. */
const starts = computed(() => (choice.value === NEW ? props.file.title : undefined));
defineExpose({ sort, ready, starts });

const asking = ref(false);
async function remove(): Promise<void> {
  const params = { path: { waiting_id: props.file.id } };
  if (!(await run(() => unwrap(api.DELETE('/api/v1/waiting/{waiting_id}', { params }))))) return;
  asking.value = false;
  emit('removed');
}

const about = computed(() => [size(props.file.size), moment(props.file.created_at)].join(', '));
const picture = computed(() => {
  const { id, picture, plate } = props.file;
  if (!picture && !plate) return undefined;
  return `/api/v1/waiting/${id}/picture?${picture ? `tag=${picture.tag}` : `plate=${plate}`}`;
});
const place = computed(() => props.done ?? props.file.known);
const address = ({ project_id, file_id }: Place) => ({ path: `/projects/${project_id}`, query: { file: file_id } });
</script>

<template>
  <li>
    <ProjectPicture :src="picture" />
    <span class="text">
      <strong><FileName :name="file.name" /></strong>
      <span class="muted">{{ about }}</span>
    </span>

    <div class="where">
      <p v-if="place" class="said">
        <UiStatus :kind="done ? 'success' : 'warning'" :role="done ? 'status' : undefined">
          <span>
            {{ t(done ? 'waiting.sorted' : 'waiting.known') }}
            <RouterLink :to="address(place)">{{ t('waiting.place', { ...place }) }}</RouterLink>
          </span>
        </UiStatus>
      </p>
      <template v-else>
        <UiSelect
          :model-value="choice"
          :label="t('waiting.where', { name: file.name })"
          :options="options"
          bare
          @update:model-value="choose"
        />
        <UiSelect
          v-if="fates.length > 1 || becomes"
          v-model="becomes"
          :label="t('files.goes', { name: file.name })"
          :options="fates"
          bare
        />
      </template>
      <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    </div>

    <template v-if="!done">
      <UiButton
        v-if="file.known"
        class="act"
        :busy="busy"
        :aria-label="t('common.action_on', { action: t('waiting.remove'), subject: file.name })"
        @click="asking = true"
      >
        {{ t('waiting.remove') }}
      </UiButton>
      <UiButton
        v-else
        class="act"
        :busy="busy"
        :disabled="!ready"
        :aria-label="t('common.action_on', { action: t('waiting.sort'), subject: file.name })"
        @click="sort()"
      >
        {{ t('waiting.sort') }}
      </UiButton>
      <button
        v-if="!file.known"
        type="button"
        class="remove"
        :disabled="busy"
        :aria-label="t('common.action_on', { action: t('waiting.remove'), subject: file.name })"
        @click="asking = true"
      >
        <UiIcon name="close" />
      </button>
    </template>

    <UiConfirm
      v-model:open="asking"
      :title="t('waiting.remove_title', { name: file.name })"
      :text="file.known ? t('waiting.remove_known', { ...file.known }) : t('waiting.remove_text')"
      :action="t('waiting.remove')"
      :busy="busy"
      :error="error"
      @confirm="remove"
    />
  </li>
</template>

<style scoped>
/* On a phone, the list has the whole width: what it says is long, and must be read. */
li {
  --button-side: var(--space-4);

  display: grid;
  grid-template-columns: 4.5rem minmax(0, 1fr) var(--touch);
  align-items: start;
  gap: var(--space-3);
  padding-block: var(--space-2);
  border-top: 1px solid var(--line);
}

li:last-child {
  border-bottom: 1px solid var(--line);
}

.text {
  display: grid;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}

.where {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-column: 1 / -1;
  gap: var(--space-2);
}

.act {
  grid-column: 1 / 3;
  justify-self: start;
}

.remove {
  display: grid;
  grid-row: 1;
  grid-column: 3;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}

.remove:hover {
  background: var(--surface-hover);
}

.error {
  color: var(--danger);
  font-size: var(--text-sm);
  font-weight: var(--weight-strong);
}

@container (width >= 30rem) {
  /* What is said instead of the list is on the line of the button. */
  .said {
    display: grid;
    align-content: center;
    min-height: var(--touch);
  }
}

@container (30rem <= width < 52rem) {
  /* Where it goes and the button are one gesture: together, under the name. */
  li {
    grid-template-columns: 4.5rem minmax(0, 1fr) 7.5rem;
  }

  .where {
    grid-column: 2;
  }

  .act {
    grid-column: 3;
    justify-self: stretch;
  }

  .remove {
    justify-self: end;
  }
}

@container (width >= 52rem) {
  /* On the line of the picture. A long name goes on below, and pulls nothing down with it. */
  li {
    --picture: calc(4.5rem * 3 / 4);
    --inset: calc((var(--picture) - var(--touch)) / 2);

    grid-template-columns: 4.5rem minmax(0, 1fr) 22.5rem 7.5rem var(--touch);
  }

  .text {
    align-content: center;
    min-height: var(--picture);
  }

  .where,
  .act {
    grid-column: auto;
  }

  .where,
  .act,
  .remove {
    margin-block: var(--inset);
  }

  .act {
    justify-self: stretch;
  }

  .remove {
    grid-column: 5;
  }
}
</style>
