<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type Project, type ProjectFile, unwrap } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiIcon from '@/components/UiIcon.vue';
import UiMenu from '@/components/UiMenu.vue';

import FilePanel from './FilePanel.vue';
import LinksSection from './LinksSection.vue';
import MembersDialog from './MembersDialog.vue';
import NotesSection from './NotesSection.vue';
import PhotosSection from './PhotosSection.vue';
import ProjectDialog from './ProjectDialog.vue';
import UploadDialog from './UploadDialog.vue';
import VersionBand from './VersionBand.vue';

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const loading = useAction();
const removal = useAction();

const project = ref<Project>();
const id = computed(() => String(route.params.id));
const path = computed(() => ({ path: { project_id: id.value } }));

async function load(): Promise<void> {
  await loading.run(async () => {
    project.value = await unwrap(api.GET('/api/v1/projects/{project_id}', { params: path.value }));
  });
}
watch(id, load, { immediate: true });

const canEdit = computed(() => !!project.value && project.value.role !== 'viewer');
const isOwner = computed(() => project.value?.role === 'owner');

/** The file and the version shown: the first file and its current version, until one is chosen. */
const fileId = ref<string>();
const number = ref<number>();
const file = computed(
  () => project.value?.files.find((one) => one.id === fileId.value) ?? project.value?.files[0],
);
const version = computed(
  () =>
    file.value?.versions.find((one) => one.number === number.value) ?? file.value?.versions.at(-1),
);

function select(chosen?: ProjectFile, chosenNumber?: number): void {
  fileId.value = chosen?.id;
  number.value = chosenNumber;
}

const editing = ref(false);
const sharing = ref(false);
const deleting = ref(false);
const menu = computed(() => [
  ...(canEdit.value ? [{ label: t('project.edit'), act: () => (editing.value = true) }] : []),
  { label: t('members.title'), act: () => (sharing.value = true) },
  ...(canEdit.value ? [{ label: t('trash.title'), act: () => void router.push('/trash') }] : []),
  ...(isOwner.value
    ? [{ label: t('project.delete'), danger: true, act: () => (deleting.value = true) }]
    : []),
]);

async function remove(): Promise<void> {
  const done = await removal.run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}', { params: path.value })),
  );
  if (done) await router.replace('/projects');
}

/** Files on their way in, for a new version of a file or for anything. */
const uploading = ref(false);
const target = ref<ProjectFile>();
const dropped = ref<File[]>([]);

function upload(forFile?: ProjectFile, files: File[] = []): void {
  target.value = forFile;
  dropped.value = files;
  uploading.value = true;
}

async function added(last: ProjectFile): Promise<void> {
  await load();
  select(last);
}

/** Files can be dropped anywhere on the page. */
function onDrag(event: DragEvent): void {
  if (!canEdit.value || !event.dataTransfer?.types.includes('Files')) return;
  event.preventDefault();
  if (event.type === 'drop' && !uploading.value) upload(undefined, [...event.dataTransfer.files]);
}
window.addEventListener('dragover', onDrag);
window.addEventListener('drop', onDrag);
onBeforeUnmount(() => {
  window.removeEventListener('dragover', onDrag);
  window.removeEventListener('drop', onDrag);
});
</script>

<template>
  <UiEmpty
    v-if="loading.error.value && !project"
    :title="t('project.unavailable')"
    :text="t(`errors.${loading.error.value}`)"
  >
    <RouterLink to="/projects">{{ t('project.back') }}</RouterLink>
  </UiEmpty>

  <template v-if="project">
    <div class="stage" :class="{ bare: !file }">
      <header>
        <div class="top">
          <RouterLink to="/projects" class="back"><UiIcon name="back" />{{ t('library.title') }}</RouterLink>
          <UiMenu :label="t('project.menu')" :items="menu" />
        </div>
        <h1>{{ project.title }}</h1>
        <p class="muted">{{ t(`status.${project.status}`) }}</p>
        <p v-if="project.description" class="description">{{ project.description }}</p>
      </header>

      <ProjectPicture
        class="object"
        :project-id="project.id"
        :photo-id="project.photos[0]?.id ?? null"
        full
      />

      <FilePanel
        v-if="file && version"
        class="panel"
        :project="project"
        :file="file"
        :version="version"
        @changed="load"
        @select="select"
        @add="upload()"
      />

      <VersionBand
        v-if="file && version"
        class="band"
        :file="file"
        :current="version.number"
        @select="select(file, $event)"
      />

      <div class="actions">
        <UiButton v-if="canEdit" variant="primary" @click="upload(file)">
          {{ t(file ? 'files.add_version' : 'files.add') }}
        </UiButton>
        <UiButton
          v-if="file && version"
          :href="`/api/v1/projects/${project.id}/files/${file.id}/versions/${version.number}/content`"
        >
          {{ t('common.download') }}
        </UiButton>
        <p v-if="!file" class="muted">{{ t(canEdit ? 'files.empty' : 'files.empty_viewer') }}</p>
      </div>
    </div>

    <div class="sections">
      <div><NotesSection :project="project" :editable="canEdit" @changed="load" /></div>
      <div>
        <PhotosSection :project="project" :editable="canEdit" @changed="load" />
        <LinksSection :project="project" :editable="canEdit" @changed="load" />
      </div>
    </div>

    <ProjectDialog v-model:open="editing" :project="project" @saved="project = $event" />
    <MembersDialog v-model:open="sharing" :project="project" @changed="project = $event" />
    <UploadDialog
      v-model:open="uploading"
      :project="project"
      :target="target"
      :dropped="dropped"
      @added="added"
    />
    <UiConfirm
      v-model:open="deleting"
      :title="t('project.delete_title', { title: project.title })"
      :text="t('project.delete_text')"
      :action="t('project.delete')"
      :busy="removal.busy.value"
      :error="removal.error.value"
      @confirm="remove"
    />
  </template>
</template>

<style scoped>
.stage {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-6);
}

header {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-2);
}

.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-right: calc(var(--space-3) * -1);
}

.back {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: var(--touch);
  text-decoration: none;
}

.description {
  max-width: 34rem;
  white-space: pre-line;
}

.object {
  max-height: 60dvh;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.actions > .primary {
  flex: 1 0 auto;
}

/* Edge to edge, like the front of a workbench */
.band {
  margin-inline: calc(var(--gutter) * -1);
  padding-inline: var(--gutter);
}

.sections,
.sections > div {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-10);
}

@media (width >= 40rem) {
  .actions > .primary {
    flex: none;
  }
}

@media (width >= 64rem) {
  .stage {
    grid-template:
      'header object panel' 1fr
      'actions object panel' auto
      'band band band' auto / minmax(21rem, 1fr) minmax(0, 1.6fr) minmax(16rem, 20rem);
    column-gap: var(--space-10);
    min-height: min(44rem, 85dvh);
  }

  .stage.bare {
    grid-template:
      'header object' 1fr
      'actions object' auto / minmax(21rem, 1fr) minmax(0, 1.6fr);
    min-height: 26rem;
  }

  .sections {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    column-gap: var(--space-12);
    padding-top: var(--space-4);
  }

  header {
    grid-area: header;
  }

  .object {
    grid-area: object;
    align-self: center;
  }

  .panel {
    grid-area: panel;
  }

  .actions {
    grid-area: actions;
    align-self: end;
  }

  .band {
    grid-area: band;
  }
}
</style>
