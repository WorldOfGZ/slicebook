<script setup lang="ts">
import { ref, useTemplateRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectFile, unwrap } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import { useSizes } from '@/i18n/format';

/** Sends files: a new version of `target`, or anything, where a known name adds a version. */
const props = defineProps<{ project: Project; target?: ProjectFile; dropped: File[] }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ added: [last: ProjectFile] }>();
const { t } = useI18n();
const size = useSizes();
const { busy, error, run } = useAction();

const files = ref<File[]>([]);
const comment = ref('');
const progress = ref(0);
const picker = useTemplateRef<HTMLInputElement>('picker');
let sending: AbortController | undefined;

watch(open, (now) => {
  if (!now) {
    sending?.abort();
    return;
  }
  error.value = undefined;
  comment.value = '';
  files.value = props.dropped;
});

function pick(event: Event): void {
  files.value = [...((event.target as HTMLInputElement).files ?? [])];
  error.value = undefined;
}

/** What the server will do with a file, said before it is sent. */
function fate(file: File): string {
  const name = file.name.toLocaleLowerCase();
  const known =
    props.target ?? props.project.files.find((one) => one.name.toLocaleLowerCase() === name);
  return known ? t('files.becomes_version', { name: known.name }) : t('files.becomes_file');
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
        file_id: props.target?.id,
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
  <UiDialog v-model:open="open" :title="t(target ? 'files.add_version' : 'files.add')">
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
        <li v-for="file in files" :key="file.name">
          <strong>{{ file.name }}</strong>
          <span class="muted">{{ [size(file.size), fate(file)].join(', ') }}</span>
        </li>
      </ul>
      <p v-else class="muted">{{ t(target ? 'files.choose_version' : 'files.choose_any') }}</p>
      <div>
        <UiButton :busy="busy" @click="picker?.click()">
          {{ t(files.length ? 'files.choose_other' : 'files.choose') }}
        </UiButton>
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
</template>

<style scoped>
ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  overflow-wrap: anywhere;
}

li .muted {
  font-size: var(--text-sm);
}
</style>
