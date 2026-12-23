<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Offer, type Print, type Project, unwrap } from '@/api/client';
import PrintList from '@/components/PrintList.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates } from '@/i18n/format';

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
const { day } = useDates();
const { busy, error, run } = useAction();

const edited = ref<Print>();
const prints = computed(() =>
  [...props.project.prints].reverse().map((print) => ({ project_id: props.project.id, print })),
);

const removing = ref(false);
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}
async function remove(): Promise<void> {
  const print = edited.value;
  if (!print) return;
  const path = { project_id: props.project.id, print_id: print.id };
  const done = await run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/prints/{print_id}', { params: { path } })),
  );
  if (!done) return;
  removing.value = false;
  edited.value = undefined;
  emit('changed');
}
</script>

<template>
  <UiSection v-if="prints.length" :title="t('prints.title')">
    <template v-if="editable" #action>
      <UiButton @click="adding = true">{{ t('prints.add') }}</UiButton>
    </template>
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
      <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('common.delete') }}</UiButton>
    </PrintDialog>
    <UiConfirm
      v-model:open="removing"
      :title="t('prints.delete_title', { date: edited && day(edited.printed_at) })"
      :text="t('prints.delete_text')"
      :action="t('common.delete')"
      :busy="busy"
      :error="error"
      @confirm="remove"
    />
  </template>
</template>
