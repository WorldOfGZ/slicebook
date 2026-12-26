<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type ImportFolder, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useSizes } from '@/i18n/format';

/** Folders that wait on the server, and what each one would become. */
const { t } = useI18n();
const size = useSizes();
const list = useAction();
const starting = useAction();

const folders = ref<ImportFolder[]>();
const rows = computed(() => (folders.value ?? []).map((folder) => ({ ...folder, id: folder.name })));

/** An import goes on by itself on the server: look again until it is over. */
let again = 0;
const load = () =>
  list.run(async () => {
    clearTimeout(again);
    folders.value = await unwrap(api.GET('/api/v1/imports'));
    if (folders.value.some(working)) again = window.setTimeout(load, 1000);
  });
void load();
onBeforeUnmount(() => clearTimeout(again));

const working = ({ job }: ImportFolder) => !!job && ['waiting', 'running'].includes(job.state);
const finished = ({ job }: ImportFolder) => job?.state === 'done';
const describe = ({ files, notes, photos, size: bytes }: ImportFolder) =>
  [
    t('imports.files', files.length),
    notes && t('imports.notes', notes),
    photos && t('imports.photos', photos),
    size(bytes),
  ]
    .filter(Boolean)
    .join(', ');

const chosen = ref<ImportFolder>();
const title = ref('');
const remove = ref(false);
function choose(folder?: ImportFolder): void {
  starting.error.value = undefined;
  chosen.value = folder;
  title.value = folder?.title ?? '';
  remove.value = false;
}

async function start(): Promise<void> {
  const body = { name: chosen.value?.name ?? '', title: title.value, remove: remove.value };
  if (!(await starting.run(() => unwrap(api.POST('/api/v1/imports', { body }))))) return;
  choose();
  await load();
}
</script>

<template>
  <UiSection :title="t('imports.title')" :text="t('imports.text')">
    <template #action>
      <UiButton :busy="list.busy.value" @click="load">{{ t('imports.refresh') }}</UiButton>
    </template>
    <UiNotice v-if="list.error.value" kind="danger">{{ t(`errors.${list.error.value}`) }}</UiNotice>
    <UiRows v-if="folders" :rows="rows" :empty="t('imports.empty')">
      <template #default="{ row }">
        <strong>{{ row.name }}</strong>
        <!-- What it holds is not known: nothing was read after its number. -->
        <UiStatus v-if="row.newer" kind="warning">{{ t('errors.export_too_new') }}</UiStatus>
        <template v-else>
          <span class="muted">{{ describe(row) }}</span>
          <span v-if="row.exported" class="muted">{{ t('imports.exported') }}</span>
        </template>
        <UiStatus v-if="row.missing.length" kind="warning">
          {{ t('imports.missing', { names: row.missing.join(', ') }) }}
        </UiStatus>
        <!-- Once it is imported, its job says what stayed. -->
        <UiStatus v-if="row.beyond && !finished(row)" kind="warning">
          {{ t('imports.beyond', { n: row.beyond }, row.beyond) }}
        </UiStatus>
        <template v-if="row.job">
          <UiStatus v-if="working(row)">{{ t('imports.running', { done: row.job.done, total: row.job.total }) }}</UiStatus>
          <UiStatus v-else-if="row.job.error" kind="danger">{{ t(`errors.${row.job.error}`) }}</UiStatus>
          <UiStatus v-else kind="success">{{ t('imports.done') }}</UiStatus>
          <UiStatus v-if="row.job.beyond && finished(row)" kind="warning">
            {{ t('imports.beyond_done', { n: row.job.beyond }, row.job.beyond) }}
          </UiStatus>
          <UiStatus v-if="row.job.changed.length" kind="warning">
            {{ t('imports.changed', { names: row.job.changed.join(', ') }) }}
          </UiStatus>
          <span v-if="row.job.left.length" class="muted">{{ t('imports.left', { names: row.job.left.join(', ') }) }}</span>
          <RouterLink v-if="row.job.project_id && !working(row)" :to="`/projects/${row.job.project_id}`">
            {{ t('imports.open') }}
          </RouterLink>
        </template>
      </template>
      <template #actions="{ row }">
        <UiButton v-if="!row.newer" :busy="working(row)" :aria-label="t('imports.import_one', { name: row.name })" @click="choose(row)">
          {{ t('imports.import') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiDialog :open="!!chosen" :title="t('imports.import_one', { name: chosen?.name })" @update:open="choose()">
    <UiForm :submit="t('imports.import')" :busy="starting.busy.value" :error="starting.error.value" @submit="start">
      <UiNotice v-if="chosen?.beyond" kind="warning">{{ t('imports.beyond', { n: chosen.beyond }, chosen.beyond) }}</UiNotice>
      <UiField v-model="title" :label="t('project.title')" maxlength="120" required autocomplete="off" />
      <ul v-if="chosen" class="files">
        <li v-for="file in chosen.files.slice(0, 30)" :key="file.name">
          {{ t('imports.versions', { name: file.name, n: file.versions }, file.versions) }}
        </li>
      </ul>
      <div>
        <UiSwitch v-model="remove" :label="t('imports.remove')" />
        <p class="muted hint">{{ t('imports.remove_text') }}</p>
      </div>
    </UiForm>
  </UiDialog>
</template>

<style scoped>
.files {
  display: grid;
  gap: var(--space-1);
  max-height: 14rem;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  font-size: var(--text-sm);
  list-style: none;
}

.hint {
  font-size: var(--text-sm);
}
</style>
