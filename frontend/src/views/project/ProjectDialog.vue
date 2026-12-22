<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, PROJECT_STATUSES, type ProjectStatus, unwrap } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTextArea from '@/components/UiTextArea.vue';

/** Creates a project, or changes the one it is given. */
const props = defineProps<{ project?: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [project: Project] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const title = ref('');
const description = ref('');
const status = ref<ProjectStatus>('active');
const tags = ref('');
const statuses = computed(() =>
  PROJECT_STATUSES.map((value) => ({ value, label: t(`library.filter_${value}`) })),
);

watch(open, () => {
  error.value = undefined;
  title.value = props.project?.title ?? '';
  description.value = props.project?.description ?? '';
  status.value = props.project?.status ?? 'active';
  tags.value = props.project?.tags.join(', ') ?? '';
});

async function save(): Promise<void> {
  const body = {
    title: title.value,
    description: description.value,
    status: status.value,
    tags: tags.value.split(',').map((tag) => tag.trim()).filter(Boolean),
  };
  await run(async () => {
    const saved = await unwrap(
      props.project
        ? api.PATCH('/api/v1/projects/{project_id}', {
            params: { path: { project_id: props.project.id } },
            body,
          })
        : api.POST('/api/v1/projects', { body }),
    );
    open.value = false;
    emit('saved', saved);
  });
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t(project ? 'project.edit' : 'library.new')">
    <UiForm
      :submit="t(project ? 'common.save' : 'project.create')"
      :busy="busy"
      :error="error"
      @submit="save"
    >
      <UiField v-model="title" :label="t('project.title')" maxlength="120" required autocomplete="off" />
      <UiTextArea
        v-model="description"
        :label="t('project.description')"
        :hint="t('project.description_hint')"
        maxlength="5000"
      />
      <UiField v-model="tags" :label="t('project.tags')" :hint="t('project.tags_hint')" maxlength="400" autocomplete="off" />
      <UiSelect v-model="status" :label="t('project.status')" :options="statuses" />
    </UiForm>
  </UiDialog>
</template>
