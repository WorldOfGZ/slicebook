<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, unwrap } from '@/api/client';
import FileName from '@/components/FileName.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';

import { photosIn, standIns } from './files';

/**
 * The object or the photo that stands for a project in lists. One that came with a 3MF joins the
 * photos of the project once it is chosen.
 */
const TAKE = '/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/photos/{photo}';

const props = defineProps<{ project: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ chosen: [project: Project] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const all = computed(() => standIns(props.project));
const brought = computed(() =>
  props.project.files
    .map((file) => ({
      file,
      photos: photosIn(file).map((photo) => ({ ...photo, id: `${file.id}/${photo.photo}` })),
    }))
    .filter(({ photos }) => photos.length),
);
const chosen = ref<string>();
watch(open, () => {
  error.value = undefined;
  // What stands for it now, chosen or not.
  const now = props.project.cover ?? all.value.find((one) => one.object || one.photoId)?.id;
  chosen.value = now;
});

/** What the server knows by an identifier: a photo that is still in a file has none. */
async function known(id: string): Promise<string> {
  const photo = brought.value.flatMap(({ photos }) => photos).find((one) => one.id === id);
  if (!photo) return id;
  const path = { ...photo, project_id: props.project.id };
  return (await unwrap(api.POST(TAKE, { params: { path } }))).id;
}

async function save(picked?: string): Promise<void> {
  await run(async () => {
    const item = picked && (await known(picked));
    const project = await unwrap(
      api.PUT('/api/v1/projects/{project_id}/cover', {
        params: { path: { project_id: props.project.id } },
        body: { item_id: item ?? null },
      }),
    );
    open.value = false;
    emit('chosen', project);
  });
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('project.cover_title')" :text="t('project.cover_text')">
    <UiForm :submit="t('common.save')" :busy="busy || !chosen" :error="error" @submit="save(chosen)">
      <div class="choices">
        <fieldset v-if="all.length">
          <legend class="visually-hidden">{{ t('project.cover_title') }}</legend>
          <label v-for="one in all" :key="one.id">
            <input v-model="chosen" type="radio" name="cover" :value="one.id" class="visually-hidden" />
            <ProjectPicture :project-id="project.id" :object="one.object" :photo-id="one.photoId" :framing="one.framing" />
            <span v-if="one.photoId" class="name">{{ one.name || t('photos.untitled') }}</span>
            <FileName v-else class="name" :name="one.name" />
          </label>
        </fieldset>
        <fieldset v-for="{ file, photos } in brought" :key="file.id">
          <legend>
            <FileName :name="t('project.cover_brought', { name: file.name })" />
          </legend>
          <p class="muted">{{ t('project.cover_joins') }}</p>
          <label v-for="photo in photos" :key="photo.id">
            <input v-model="chosen" type="radio" name="cover" :value="photo.id" class="visually-hidden" />
            <ProjectPicture :project-id="project.id" :file-photo="photo" />
            <span class="visually-hidden">{{ t('project.cover_photo', { number: photo.photo }) }}</span>
          </label>
        </fieldset>
      </div>
      <template v-if="project.cover" #actions>
        <UiButton :busy="busy" @click="save()">{{ t('project.cover_automatic') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>

<style scoped>
.choices {
  display: grid;
  gap: var(--space-6);
  max-height: 50dvh;
  overflow-y: auto;
}

fieldset {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(7.5rem, 1fr));
  gap: var(--space-3) var(--space-4);
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

legend {
  padding: 0;
  font-weight: var(--weight-strong);
}

fieldset p {
  grid-column: 1 / -1;
  margin: 0;
  font-size: var(--text-sm);
}

/* The same mark as on the version shown. */
label {
  position: relative;
  display: grid;
  align-content: start;
  gap: var(--space-1);
  min-width: 0;
  padding-block: var(--space-2);
  border-top: 4px solid transparent;
  cursor: pointer;
}

label:has(:checked) {
  border-top-color: var(--action);
  font-weight: var(--weight-strong);
}

label:has(:focus-visible) {
  outline: var(--focus-ring);
  outline-offset: -2px;
}

.name {
  font-size: var(--text-sm);
}
</style>
