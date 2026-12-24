<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type FittingFile, type Printer, type Project, type ProjectSummary, unwrap } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiSelect from '@/components/UiSelect.vue';
import { keyOf, versionsOf } from '@/views/project/files';

/** Someone knows where a job comes from, when its name says nothing, or fits several projects. */
const props = defineProps<{
  printer: Printer;
  /** Those that the account may change. */
  projects: ProjectSummary[];
}>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ claimed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();
const { error: missing, run: load } = useAction();

const fits = ref<FittingFile[]>([]);
const projectId = ref('');
const project = ref<Project>();
const printed = ref('');
const plate = ref('');

/** Those that have this name come first. */
const options = computed(() => {
  const fitting = ({ id }: ProjectSummary) => Number(!fits.value.some((fit) => fit.project_id === id));
  return [
    { value: '', label: t('printers.claim_none') },
    ...props.projects
      .toSorted((a, b) => fitting(a) - fitting(b))
      .map(({ id, title }) => ({ value: id, label: title })),
  ];
});
const versions = computed(() => (project.value ? versionsOf(project.value) : []));
const files = computed(() =>
  versions.value.map((one) => ({
    value: keyOf(one),
    label: t('files.name_version', { name: one.file.name, number: one.version.number }),
  })),
);
const picked = computed(() => versions.value.find((one) => keyOf(one) === printed.value));
const plates = computed(() => {
  const all = picked.value?.version.details?.plates ?? [];
  return all.length > 1 ? all : [];
});

const PRINTER = '/api/v1/printers/{printer_id}';
const params = { path: { printer_id: props.printer.id } };

async function choose(id: string): Promise<void> {
  projectId.value = id;
  project.value = undefined;
  if (!id) return;
  const found = await unwrap(api.GET('/api/v1/projects/{project_id}', { params: { path: { project_id: id } } }));
  // Someone chose another one in the meantime.
  if (projectId.value !== id) return;
  project.value = found;
  const fit = fits.value.find((one) => one.project_id === id);
  pick(fit ? `${fit.version.file_id}/${fit.version.number}` : (files.value[0]?.value ?? ''), fit?.plate);
}

function pick(version: string, known?: number | null): void {
  printed.value = version;
  plate.value = String(known ?? plates.value[0]?.number ?? '');
}

void load(async () => {
  fits.value = await unwrap(api.GET(`${PRINTER}/fits`, { params }));
  // Nothing was chosen while the answer was on its way.
  if (fits.value[0] && !projectId.value) await choose(fits.value[0].project_id);
});

async function save(): Promise<void> {
  const { file, version } = picked.value ?? {};
  if (!file || !version) return;
  const body = {
    project_id: projectId.value,
    version: { file_id: file.id, number: version.number },
    plate: plates.value.length ? Number(plate.value) : null,
  };
  if (!(await run(() => unwrap(api.PUT(`${PRINTER}/job`, { params, body }))))) return;
  open.value = false;
  emit('claimed');
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('printers.claim')" :text="t('printers.claim_text')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error ?? missing" @submit="save">
      <p v-if="printer.file" class="name">{{ printer.file }}</p>
      <UiSelect
        :model-value="projectId"
        :label="t('printers.claim_project')"
        :hint="fits.length > 1 ? t('printers.claim_several') : undefined"
        :options="options"
        required
        @update:model-value="load(() => choose($event))"
      />
      <UiSelect
        v-if="project"
        :model-value="printed"
        :label="t('prints.file')"
        :options="files"
        required
        @update:model-value="pick"
      />
      <UiSelect
        v-if="plates.length"
        v-model="plate"
        :label="t('prints.plate')"
        :options="plates.map(({ number }) => ({ value: String(number), label: t('files.plate', { number }) }))"
      />
    </UiForm>
  </UiDialog>
</template>

<style scoped>
.name {
  overflow-wrap: anywhere;
  font-weight: var(--weight-strong);
}
</style>
