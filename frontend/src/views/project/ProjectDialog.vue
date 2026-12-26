<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, PROJECT_STATUSES, type ProjectStatus, unwrap } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTags from '@/components/UiTags.vue';
import UiTextArea from '@/components/UiTextArea.vue';

import CreditFields from './CreditFields.vue';

/** Creates a project, or changes the one it is given. */
const props = defineProps<{ project?: Project }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ saved: [project: Project] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const title = ref('');
const description = ref('');
const status = ref<ProjectStatus>('active');
const tags = ref<string[]>([]);
const known = ref<string[]>([]);
const designer = ref('');
const license = ref('');
const origin = ref('');
const statuses = computed(() =>
  PROJECT_STATUSES.map((value) => ({ value, label: t(`library.filter_${value}`) })),
);

/** The tags of the other projects, the most common first. */
async function learn(): Promise<void> {
  try {
    const counts = new Map<string, number>();
    for (const project of await unwrap(api.GET('/api/v1/projects'))) {
      for (const tag of project.tags) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
    known.value = [...counts]
      .sort(([a, one], [b, other]) => other - one || a.localeCompare(b))
      .map(([tag]) => tag);
  } catch {
    // Tags can still be typed.
  }
}

watch(open, (now) => {
  if (now) void learn();
  error.value = undefined;
  title.value = props.project?.title ?? '';
  description.value = props.project?.description ?? '';
  status.value = props.project?.status ?? 'active';
  tags.value = [...(props.project?.tags ?? [])];
  designer.value = props.project?.designer ?? '';
  license.value = props.project?.license ?? '';
  origin.value = props.project?.origin ?? '';
});

async function save(): Promise<void> {
  const body = {
    title: title.value,
    description: description.value,
    status: status.value,
    tags: tags.value,
    designer: designer.value,
    license: license.value,
    origin: origin.value,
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
      <UiTags v-model="tags" :label="t('project.tags')" :hint="t('project.tags_hint')" :known="known" :max="20" />
      <UiSelect v-model="status" :label="t('project.status')" :options="statuses" />
      <CreditFields v-model:designer="designer" v-model:license="license" v-model:origin="origin" :project="project" />
    </UiForm>
  </UiDialog>
</template>
