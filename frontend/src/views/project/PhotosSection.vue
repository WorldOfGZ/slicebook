<script setup lang="ts">
import { computed, ref, useTemplateRef } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Photo, type Project, unwrap } from '@/api/client';
import { patiently, sendFile } from '@/api/upload';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiSection from '@/components/UiSection.vue';
import { framed } from '@/framing';
import { useLeaving } from '@/leaving';
import { redraw } from '@/photo';

import PhotoDialog from './PhotoDialog.vue';

const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const sending = useAction();
const progress = ref(0);
useLeaving(sending.busy);
/** Those of a print are shown with it. */
const photos = computed(() => props.project.photos.filter(({ print_id }) => !print_id));
const picker = useTemplateRef<HTMLInputElement>('picker');

const address = (photo: Photo) => `/api/v1/projects/${props.project.id}/photos/${photo.id}/preview`;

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
        <button type="button" @click="shown = photo">
          <img
            :src="address(photo)"
            :alt="photo.caption || t('photos.untitled')"
            :style="framed(photo.framing)"
            loading="lazy"
          />
        </button>
        <span v-if="photo.caption" class="muted">{{ photo.caption }}</span>
      </li>
    </ul>
  </UiSection>

  <PhotoDialog v-model="shown" :project-id="project.id" :editable="editable" @changed="emit('changed')" />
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
</style>
