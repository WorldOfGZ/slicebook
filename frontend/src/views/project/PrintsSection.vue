<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, type Print, type Project, unwrap } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';

import type { Chosen } from './files';
import PrintDialog from './PrintDialog.vue';

/** The prints of a project. Nothing is here for those who do not write them down. */
const props = defineProps<{
  project: Project;
  chosen?: Chosen;
  /** A print that a printer proposes. */
  offer?: Offer;
  editable: boolean;
}>();
/** Writing a new print down: the button is next to the object. */
const adding = defineModel<boolean>('adding', { required: true });
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const edited = ref<Print>();
const prints = computed(() =>
  [...props.project.prints].reverse().map((print) => ({ project_id: props.project.id, print })),
);

async function remove(): Promise<void> {
  const print = edited.value;
  if (!print) return;
  const path = { project_id: props.project.id, print_id: print.id };
  const done = await run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/prints/{print_id}', { params: { path } })),
  );
  if (!done) return;
  edited.value = undefined;
  emit('changed');
}
</script>

<template>
  <UiSection v-if="prints.length" :title="t('prints.title')">
    <template v-if="editable" #action>
      <UiButton @click="adding = true">{{ t('prints.add') }}</UiButton>
    </template>
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <PrintList :prints="prints" empty="" :editable="editable" @edit="edited = $event" />
  </UiSection>

  <template v-if="editable">
    <PrintDialog v-model:open="adding" :project="project" :chosen="chosen" :offer="offer" @saved="emit('changed')" />
    <PrintDialog
      v-if="edited"
      :key="edited.id"
      :open="true"
      :project="project"
      :print="edited"
      @update:open="edited = undefined"
      @saved="emit('changed')"
    >
      <UiButton variant="danger-quiet" :busy="busy" @click="remove">{{ t('common.delete') }}</UiButton>
    </PrintDialog>
  </template>
</template>
