<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectFile, unwrap } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import FileName from '@/components/FileName.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import { useSizes } from '@/i18n/format';
import { useLeaving } from '@/leaving';

import { destinations } from './names';

/** Sends files: a new version of `target`, or anything, where a known name adds a version. */
const props = defineProps<{ project: Project; target?: ProjectFile; dropped: File[] }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ added: [last: ProjectFile] }>();
const { t } = useI18n();
const size = useSizes();
const { busy, error, run } = useAction();

const files = ref<File[]>([]);
/** Where each file goes: a file of the project, by its identifier, or nothing for a new one. */
const NEW = '';
const goes = ref(new Map<File, string>());
const comment = ref('');
const progress = ref(0);
const picker = useTemplateRef<HTMLInputElement>('picker');
let sending: AbortController | undefined;

/** Closing the window stops what is being sent: not without a yes. */
const stopping = ref(false);
function close(): void {
  if (busy.value) stopping.value = true;
  else open.value = false;
}
function stop(): void {
  stopping.value = false;
  open.value = false;
}
watch(busy, () => (stopping.value = false));
useLeaving(busy);

watch(open, (now) => {
  if (!now) {
    sending?.abort();
    return;
  }
  error.value = undefined;
  comment.value = '';
  files.value = [];
  add(props.dropped);
});
watch(
  () => props.dropped,
  (more) => {
    if (open.value) add(more);
  },
);

/** One file for a new version, or all of them. The last one with a name replaces the others. */
function add(more: File[]): void {
  if (busy.value) return;
  error.value = undefined;
  if (props.target) files.value = more.length ? more.slice(0, 1) : files.value;
  else {
    const names = new Set(more.map(({ name }) => name));
    files.value = [...files.value.filter(({ name }) => !names.has(name)), ...more]
      // Several versions sent at once keep their order.
      .sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  }
  for (const file of more) goes.value.set(file, propose(file));
}

function pick(event: Event): void {
  const input = event.target as HTMLInputElement;
  add([...(input.files ?? [])]);
  // So that the same file can be chosen again.
  input.value = '';
}

const forget = (file: File) => (files.value = files.value.filter((one) => one !== file));

/** What can become of a file, said before it is sent: a new version often has a name of its own. */
const rows = computed(() =>
  files.value.map((file) => {
    const { files: fitting, same } = destinations(file.name, props.project.files);
    const fates = fitting.map(({ id, name }) => ({ value: id, label: t('files.becomes_version', { name }) }));
    // Two files cannot have the same name.
    if (!same) fates.unshift({ value: NEW, label: t('files.becomes_file') });
    const misfit = props.target && !fitting.some(({ id }) => id === props.target?.id);
    return { file, fates, misfit };
  }),
);

function propose(file: File): string {
  const { files: fitting, likely } = destinations(file.name, props.project.files);
  const wanted = props.target && fitting.find(({ id }) => id === props.target?.id);
  return (wanted ?? likely)?.id ?? NEW;
}

async function send(): Promise<void> {
  const controller = new AbortController();
  sending = controller;
  const { signal } = controller;
  const total = files.value.reduce((sum, file) => sum + file.size, 0);
  let last: ProjectFile | undefined;
  let sent = 0;
  progress.value = 0;
  const done = await run(async () => {
    for (const file of [...files.value]) {
      const uploadId = await sendFile(
        props.project.id,
        file,
        (share) => (progress.value = (sent + share * file.size) / total),
        signal,
      );
      const body = {
        upload_id: uploadId,
        name: file.name,
        file_id: goes.value.get(file) || undefined,
        comment: comment.value,
      };
      const params = { path: { project_id: props.project.id } };
      last = await patiently(
        () => unwrap(api.POST('/api/v1/projects/{project_id}/files', { params, body, signal })),
        signal,
      );
      sent += file.size;
      // After a failure, only what did not arrive is left to send again.
      files.value = files.value.filter((one) => one !== file);
    }
  });
  if (last) emit('added', last);
  if (done) open.value = false;
}
</script>

<template>
  <UiDialog :open="open" :title="t(target ? 'files.add_version' : 'files.add')" @update:open="close">
    <UiForm :submit="t('files.send')" :busy="busy || !files.length" :error="error" @submit="send">
      <input
        ref="picker"
        type="file"
        class="visually-hidden"
        tabindex="-1"
        :aria-label="t('files.choose')"
        :multiple="!target"
        @change="pick"
      />
      <ul v-if="files.length">
        <li v-for="{ file, fates, misfit } in rows" :key="file.name">
          <div class="file">
            <strong><FileName :name="file.name" /></strong>
            <span class="muted">{{ size(file.size) }}</span>
            <span v-if="misfit" class="muted">{{ t('files.other_format', { name: target?.name }) }}</span>
            <UiSelect
              :model-value="goes.get(file) ?? NEW"
              :label="t('files.goes', { name: file.name })"
              :options="fates"
              bare
              @update:model-value="goes.set(file, $event)"
            />
          </div>
          <button
            v-if="!busy"
            type="button"
            class="forget"
            :aria-label="t('files.forget', { name: file.name })"
            @click="forget(file)"
          >
            <UiIcon name="close" />
          </button>
        </li>
      </ul>
      <div v-if="!busy" class="drop">
        <p class="pointer">{{ t(target ? 'files.drop_version' : 'files.drop_here') }}</p>
        <UiButton @click="picker?.click()">
          {{ t(files.length && target ? 'files.choose_other' : files.length ? 'files.choose_more' : 'files.choose') }}
        </UiButton>
        <p v-if="!files.length" class="muted">{{ t(target ? 'files.choose_version' : 'files.choose_any') }}</p>
      </div>
      <UiTextArea
        v-model="comment"
        :label="t('files.comment')"
        :hint="t('files.comment_hint')"
        maxlength="2000"
      />
      <UiProgress v-if="busy" :label="t('files.sending')" :value="progress" />
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="stopping"
    :title="t('files.stop_title')"
    :text="t('files.stop_text')"
    :action="t('files.stop')"
    :stay="t('files.go_on')"
    @confirm="stop"
  />
</template>

<style scoped>
ul {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
  max-height: 50dvh;
  margin: 0;
  overflow-y: auto;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-2);
}

/* A line apart: each file has its own choice. */
li + li {
  padding-top: var(--space-3);
  border-top: 1px solid var(--line);
}

.file {
  display: grid;
  flex: 1;
  gap: var(--space-1);
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
}

.forget {
  display: grid;
  flex: none;
  place-items: center;
  width: var(--touch);
  height: var(--touch);
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: none;
  cursor: pointer;
}

.forget:hover {
  background: var(--surface-hover);
}

.drop {
  display: grid;
  justify-items: center;
  gap: var(--space-2);
  padding: var(--space-6) var(--space-4);
  border: 2px dashed var(--line-control);
  border-radius: var(--radius-sm);
  text-align: center;
}

.pointer {
  font-weight: var(--weight-strong);
}

.drop .muted {
  font-size: var(--text-sm);
}

/* Nothing can be dropped with a finger. */
@media (pointer: coarse) {
  .pointer {
    display: none;
  }
}

li .muted {
  font-size: var(--text-sm);
}
</style>
