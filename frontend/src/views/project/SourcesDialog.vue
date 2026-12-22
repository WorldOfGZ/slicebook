<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectFile, unwrap } from '@/api/client';
import UiDialog from '@/components/UiDialog.vue';
import UiForm from '@/components/UiForm.vue';
import UiSelect from '@/components/UiSelect.vue';

import { type Chosen, originsOf } from './files';

/**
 * Which versions a file was made from: the objects of a plate, or the CAD file of an object.
 * Suggested from its content and its name, decided by people.
 */
const props = defineProps<{ project: Project; chosen: Chosen }>();
const open = defineModel<boolean>('open', { required: true });
const emit = defineEmits<{ changed: [file: ProjectFile] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

/** For each file, the number of a version, or nothing. */
const picked = ref<Record<string, string>>({});
const suggested = ref(false);
const candidates = computed(() => originsOf(props.project, props.chosen.file));
const sliced = computed(() => props.chosen.file.role === 'sliced');
const options = (file: ProjectFile) => [
  { value: '', label: t(sliced.value ? 'sources.none' : 'sources.not_from') },
  ...[...file.versions]
    .reverse()
    .map(({ number }) => ({ value: String(number), label: t('library.version', { number }) })),
];

/** The versions that were there when the plate was sent, for the names that it holds. */
function suggest(): Record<string, string> {
  const { details, created_at } = props.chosen.version;
  // An export usually keeps the name of the file it comes from.
  const objects = sliced.value
    ? (details?.plates.flatMap((plate) => plate.objects) ?? [])
    : [props.chosen.file.name.replace(/\.\w+$/, '')];
  const named = new Set(objects.map((name) => name.toLowerCase()));
  const found: Record<string, string> = {};
  for (const { id, name, versions } of candidates.value) {
    const whole = name.toLowerCase();
    if (!named.has(whole) && !named.has(whole.replace(/\.\w+$/, ''))) continue;
    const known = versions.filter((one) => one.created_at <= created_at).at(-1);
    if (known) found[id] = String(known.number);
  }
  return found;
}

watch(open, (now) => {
  if (!now) return;
  error.value = undefined;
  const { sources } = props.chosen.version;
  const saved = sources.map(({ file_id, number }) => [file_id, String(number)]);
  picked.value = saved.length ? Object.fromEntries(saved) : suggest();
  suggested.value = !saved.length && Object.keys(picked.value).length > 0;
});

async function save(): Promise<void> {
  const { file, version } = props.chosen;
  const path = { project_id: props.project.id, file_id: file.id, number: version.number };
  const sources = Object.entries(picked.value)
    .filter(([, number]) => number)
    .map(([file_id, number]) => ({ file_id, number: Number(number) }));
  await run(async () => {
    const changed = await unwrap(
      api.PUT('/api/v1/projects/{project_id}/files/{file_id}/versions/{number}/sources', {
        params: { path },
        body: { sources },
      }),
    );
    open.value = false;
    emit('changed', changed);
  });
}
</script>

<template>
  <UiDialog v-model:open="open" :title="t('sources.title')" :text="t(sliced ? 'sources.text' : 'sources.text_cad')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <p v-if="suggested" class="muted">{{ t(sliced ? 'sources.suggested' : 'sources.suggested_cad') }}</p>
      <p v-if="!candidates.length" class="muted">{{ t('sources.empty') }}</p>
      <UiSelect
        v-for="file in candidates"
        :key="file.id"
        :model-value="picked[file.id] ?? ''"
        :label="file.name"
        :options="options(file)"
        @update:model-value="picked[file.id] = $event"
      />
    </UiForm>
  </UiDialog>
</template>
