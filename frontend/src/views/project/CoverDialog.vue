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

import { standIns } from './files';

/** The object or the photo that stands for a project in lists. */
const props = defineProps<{ project: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ chosen: [project: Project] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const all = computed(() => standIns(props.project));
const chosen = ref<string>();
watch(open, () => {
  error.value = undefined;
  // What stands for it now, chosen or not.
  const now = props.project.cover ?? all.value.find((one) => one.object || one.photoId)?.id;
  chosen.value = now;
});

async function save(item?: string): Promise<void> {
  await run(async () => {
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
      <fieldset>
        <legend class="visually-hidden">{{ t('project.cover_title') }}</legend>
        <label v-for="one in all" :key="one.id">
          <input v-model="chosen" type="radio" name="cover" :value="one.id" class="visually-hidden" />
          <ProjectPicture :project-id="project.id" :object="one.object" :photo-id="one.photoId" />
          <span v-if="one.photoId" class="name">{{ one.name || t('photos.untitled') }}</span>
          <FileName v-else class="name" :name="one.name" />
        </label>
      </fieldset>
      <template v-if="project.cover" #actions>
        <UiButton :busy="busy" @click="save()">{{ t('project.cover_automatic') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
</template>

<style scoped>
fieldset {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(7.5rem, 1fr));
  gap: var(--space-3) var(--space-4);
  max-height: 50dvh;
  margin: 0;
  overflow-y: auto;
  padding: 0;
  border: 0;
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
