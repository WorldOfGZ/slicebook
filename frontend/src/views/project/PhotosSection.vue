<script setup lang="ts">
import { computed, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Photo, type Project, unwrap } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSection from '@/components/UiSection.vue';
import { useLeaving } from '@/leaving';
import { redraw } from '@/photo';

const PHOTO = '/api/v1/projects/{project_id}/photos/{photo_id}';

const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const sending = useAction();
const change = useAction();
const progress = ref(0);
useLeaving(sending.busy);
/** Those of a print are shown with it. */
const photos = computed(() => props.project.photos.filter(({ print_id }) => !print_id));
const picker = useTemplateRef<HTMLInputElement>('picker');

const address = (photo: Photo, kind: 'preview' | 'content') =>
  `/api/v1/projects/${props.project.id}/photos/${photo.id}/${kind}`;

async function send(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement;
  const files = [...(input.files ?? [])];
  progress.value = 0;
  await sending.run(async () => {
    for (const [index, file] of files.entries()) {
      const photo = await redraw(file);
      const uploadId = await sendFile(props.project.id, photo, (share) => {
        progress.value = (index + share) / files.length;
      });
      const params = { path: { project_id: props.project.id } };
      const body = { upload_id: uploadId, caption: '' };
      await patiently(() =>
        unwrap(api.POST('/api/v1/projects/{project_id}/photos', { params, body })),
      );
    }
  });
  // The same photo can be chosen again after a failure.
  input.value = '';
  emit('changed');
}

const shown = ref<Photo>();
const removing = ref(false);
const caption = ref('');

function show(photo?: Photo): void {
  shown.value = photo;
  caption.value = photo?.caption ?? '';
  change.error.value = undefined;
}

type Path = { project_id: string; photo_id: string };

function askToRemove(): void {
  change.error.value = undefined;
  removing.value = true;
}

async function act(work: (path: Path) => Promise<unknown>): Promise<void> {
  const photo = shown.value;
  if (!photo) return;
  const path = { project_id: props.project.id, photo_id: photo.id };
  if (!(await change.run(() => work(path)))) return;
  removing.value = false;
  show();
  emit('changed');
}

const save = () =>
  act((path) => unwrap(api.PATCH(PHOTO, { params: { path }, body: { caption: caption.value } })));
const remove = () => act((path) => unwrap(api.DELETE(PHOTO, { params: { path } })));
</script>

<template>
  <UiSection v-if="editable || photos.length" :title="t('photos.title')">
    <template v-if="editable" #action>
      <div class="add">
        <HelpTip topic="photos" :subject="t('photos.title')" />
        <UiButton :busy="sending.busy.value" @click="picker?.click()">{{ t('photos.add') }}</UiButton>
      </div>
      <input
        ref="picker"
        type="file"
        accept="image/*"
        multiple
        class="visually-hidden"
        tabindex="-1"
        :aria-label="t('photos.add')"
        @change="send"
      />
    </template>
    <UiProgress v-if="sending.busy.value" :label="t('files.sending')" :value="progress" />
    <UiNotice v-if="sending.error.value" kind="danger">{{ t(`errors.${sending.error.value}`) }}</UiNotice>
    <p v-if="!photos.length" class="muted">{{ t('photos.empty') }}</p>
    <ul v-else>
      <li v-for="photo in photos" :key="photo.id">
        <button type="button" @click="show(photo)">
          <img :src="address(photo, 'preview')" :alt="photo.caption || t('photos.untitled')" loading="lazy" />
        </button>
        <span v-if="photo.caption" class="muted">{{ photo.caption }}</span>
      </li>
    </ul>
  </UiSection>

  <UiDialog
    :open="!!shown"
    :title="shown?.caption || t('photos.untitled')"
    :kept="caption !== (shown?.caption ?? '')"
    @update:open="show()"
  >
    <img v-if="shown" class="large" :src="address(shown, 'content')" :alt="shown.caption" />
    <UiForm
      v-if="editable"
      :submit="t('common.save')"
      variant="secondary"
      :busy="change.busy.value"
      :error="change.error.value"
      @submit="save"
    >
      <UiField v-model="caption" :label="t('photos.caption')" maxlength="200" autocomplete="off" />
      <template #actions>
        <UiButton variant="danger-quiet" :busy="change.busy.value" @click="askToRemove">
          {{ t('photos.delete') }}
        </UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('photos.delete_title')"
    :text="t('photos.delete_text')"
    :action="t('photos.delete')"
    :busy="change.busy.value"
    :error="change.error.value"
    @confirm="remove"
  />
</template>

<style scoped>
.add {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

ul {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9rem, 100%), 1fr));
  gap: var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: grid;
  align-content: start;
  gap: var(--space-1);
  font-size: var(--text-sm);
}

li button {
  padding: 0;
  border: 0;
  border-radius: var(--radius-md);
  background: none;
  cursor: pointer;
}

li img {
  display: block;
  width: 100%;
  border-radius: var(--radius-md);
  aspect-ratio: 4 / 3;
  object-fit: cover;
}

.large {
  max-height: 50dvh;
  margin-inline: auto;
  border-radius: var(--radius-sm);
}
</style>
