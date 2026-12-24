<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectLink, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';

const LINKS = '/api/v1/projects/{project_id}/links';
const LINK = `${LINKS}/{link_id}` as const;

const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const open = ref(false);
const edited = ref<ProjectLink>();
const title = ref('');
const url = ref('');

function edit(link?: ProjectLink): void {
  edited.value = link;
  title.value = link?.title ?? '';
  url.value = link?.url ?? '';
  error.value = undefined;
  open.value = true;
}

const removing = ref(false);
function askToRemove(): void {
  error.value = undefined;
  removing.value = true;
}

async function change(work: () => Promise<unknown>): Promise<void> {
  if (!(await run(work))) return;
  removing.value = open.value = false;
  emit('changed');
}

const pathOf = (link: ProjectLink) => ({
  path: { project_id: props.project.id, link_id: link.id },
});

function save(): Promise<void> {
  const link = edited.value;
  const body = { title: title.value, url: url.value };
  const project = { path: { project_id: props.project.id } };
  return change(() =>
    link
      ? unwrap(api.PUT(LINK, { params: pathOf(link), body }))
      : unwrap(api.POST(LINKS, { params: project, body })),
  );
}

const remove = (link: ProjectLink) =>
  change(() => unwrap(api.DELETE(LINK, { params: pathOf(link) })));
</script>

<template>
  <UiSection v-if="editable || project.links.length" :title="t('links.title')">
    <template v-if="editable" #action>
      <UiButton @click="edit()">{{ t('links.new') }}</UiButton>
    </template>
    <UiRows :rows="project.links" :empty="t('links.empty')">
      <template #default="{ row }">
        <a :href="row.url" target="_blank" rel="noopener noreferrer">{{ row.title }}</a>
        <span class="muted">{{ row.url.split('/')[2] }}</span>
      </template>
      <template v-if="editable" #actions="{ row }">
        <UiButton
          :aria-label="t('common.action_on', { action: t('common.change'), subject: row.title })"
          @click="edit(row)"
        >
          {{ t('common.change') }}
        </UiButton>
      </template>
    </UiRows>
  </UiSection>

  <UiDialog v-model:open="open" :title="t(edited ? 'links.edit' : 'links.new')">
    <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
      <UiField
        v-model="url"
        :label="t('links.url')"
        :hint="t('links.url_hint')"
        type="url"
        pattern="https?://.+"
        maxlength="2000"
        required
        autocomplete="off"
      />
      <UiField v-model="title" :label="t('links.name')" maxlength="120" required autocomplete="off" />
      <template v-if="edited" #actions>
        <UiButton variant="danger-quiet" :busy="busy" @click="askToRemove">
          {{ t('common.delete') }}
        </UiButton>
      </template>
    </UiForm>
  </UiDialog>
  <UiConfirm
    v-model:open="removing"
    :title="t('links.delete_title', { title: edited?.title })"
    :text="t('links.delete_text')"
    :action="t('common.delete')"
    :busy="busy"
    :error="error"
    @confirm="edited && remove(edited)"
  />
</template>
