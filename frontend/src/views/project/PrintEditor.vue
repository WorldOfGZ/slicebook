<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Print, type Project, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import { useDates } from '@/i18n/format';

import PrintDialog from './PrintDialog.vue';

/** Corrects a print that was written down, or deletes it. */
const props = defineProps<{ project: Project; print: Print }>();
const emit = defineEmits<{ close: []; changed: [] }>();
const { t } = useI18n();
const { day } = useDates();
const { busy, error, run } = useAction();

const removing = ref(false);
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}
async function remove(): Promise<void> {
  const path = { project_id: props.project.id, print_id: props.print.id };
  const done = await run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/prints/{print_id}', { params: { path } })),
  );
  if (!done) return;
  removing.value = false;
  emit('changed');
  emit('close');
}
</script>

<template>
  <PrintDialog :open="true" :project="project" :print="print" @update:open="emit('close')" @saved="emit('changed')">
    <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">{{ t('common.delete') }}</UiButton>
  </PrintDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('prints.delete_title', { date: day(print.printed_at) })"
    :text="t('prints.delete_text')"
    :action="t('common.delete')"
    :busy="busy"
    :error="error"
    @confirm="remove"
  />
</template>
