<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Photo, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import { CENTRED, isCut } from '@/framing';

import PhotoFrame from './PhotoFrame.vue';

const PHOTO = '/api/v1/projects/{project_id}/photos/{photo_id}';

/** A photo, large: its caption, what small pictures show of it, and the button that deletes it. */
const props = defineProps<{ projectId: string; editable: boolean }>();
const shown = defineModel<Photo | undefined>({ required: true });
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const removing = ref(false);
const caption = ref('');
const framing = ref(CENTRED);
watch(
  shown,
  (photo) => {
    caption.value = photo?.caption ?? '';
    framing.value = photo?.framing ?? CENTRED;
    error.value = undefined;
  },
  { immediate: true },
);
const address = computed(
  () => shown.value && `/api/v1/projects/${props.projectId}/photos/${shown.value.id}/content`,
);
const changed = computed(
  () => !!shown.value && (caption.value !== shown.value.caption || framing.value !== shown.value.framing),
);

function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}

type Path = { project_id: string; photo_id: string };

async function act(work: (path: Path) => Promise<unknown>): Promise<void> {
  const photo = shown.value;
  if (!photo) return;
  const path = { project_id: props.projectId, photo_id: photo.id };
  if (!(await run(() => work(path)))) return;
  removing.value = false;
  shown.value = undefined;
  emit('changed');
}

const save = () =>
  act((path) =>
    unwrap(api.PATCH(PHOTO, { params: { path }, body: { caption: caption.value, framing: framing.value } })),
  );
const remove = () => act((path) => unwrap(api.DELETE(PHOTO, { params: { path } })));
</script>

<template>
  <UiDialog
    :open="!!shown"
    :title="shown?.caption || t('photos.untitled')"
    :kept="changed"
    @update:open="shown = undefined"
  >
    <template v-if="shown && address">
      <template v-if="editable && isCut(shown)">
        <PhotoFrame v-model="framing" :photo="shown" :address="address" />
        <p class="muted">{{ t('photos.framing_text') }}</p>
      </template>
      <img v-else class="large" :src="address" :alt="shown.caption" />
    </template>
    <UiForm v-if="editable" :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <UiField v-model="caption" :label="t('photos.caption')" maxlength="200" autocomplete="off" />
      <template #actions>
        <UiButton v-if="shown && isCut(shown)" :busy="busy" @click="framing = CENTRED">{{ t('photos.centre') }}</UiButton>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('photos.delete') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('photos.delete_title')"
    :text="t('photos.delete_text')"
    :action="t('photos.delete')"
    :busy="busy"
    :error="error"
    @confirm="remove"
  />
</template>

<style scoped>
.large {
  max-height: 50dvh;
  margin-inline: auto;
  border-radius: var(--radius-sm);
}

p {
  margin: 0;
  font-size: var(--text-sm);
}
</style>
