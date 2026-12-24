<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, FILE_ROLES, type FileRole, type Print, type Project, type ProjectFile, unwrap, type Version } from '@/api/client';
import type { Difference, Shown } from '@/components/ObjectViewer.vue';
import FileName from '@/components/FileName.vue';
import HelpTip from '@/components/HelpTip.vue';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiCheck from '@/components/UiCheck.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import { formatOf } from '@/three/read';
import { nextSide } from '@/three/turn';

import ColorDialog from './ColorDialog.vue';
import { currentOf, madeOf, originsOf, pictureOf, printsOf } from './files';
import PlateList from './PlateList.vue';
import PrintedCard from './PrintedCard.vue';
import SourcesDialog from './SourcesDialog.vue';
import VersionDetails from './VersionDetails.vue';

/** The version shown, and what can be done with it. */
const props = defineProps<{
  project: Project;
  file: ProjectFile;
  version: Version;
  plate?: number;
  /** The object on screen, once it is there. */
  shown?: Shown;
  /** The older version that this one is compared with. */
  since?: Version;
  difference?: Difference;
}>();
const emit = defineEmits<{
  changed: [];
  replaced: [file: ProjectFile];
  select: [file?: ProjectFile, number?: number];
  plate: [number: number];
  print: [print: Print];
  complete: [];
}>();
const { t } = useI18n();
const { busy, error, run } = useAction();

const canEdit = computed(() => props.project.role !== 'viewer');
const isCurrent = computed(() => props.version === props.file.versions.at(-1));
const chosen = computed(() => ({ file: props.file, version: props.version }));
/** What the numbers of a comparison do not say. */
const told = computed(() => {
  const { same, recolored } = props.difference ?? {};
  if (same) return recolored ? 'recolored' : 'same';
  return recolored ? 'colors_too' : undefined;
});
const plates = computed(() => props.version.details?.plates ?? []);
const prints = computed(() => printsOf(props.project, chosen.value));
/** A CAD program also puts a picture in its files. It is not a plate: nothing is known about it. */
const preview = computed(() => {
  const [only, ...others] = plates.value;
  const known = !only || only.seconds || only.grams || only.filaments.length || only.objects.length;
  return known || others.length || props.version.details?.slicer ? undefined : pictureOf(chosen.value, only.number);
});
const origins = computed(() => madeOf(props.project, chosen.value));
/** A plate is made from meshes, and a mesh from the file of a CAD program, when it is there. */
const traceable = computed(() => props.file.role === 'sliced' || (props.file.role === 'mesh' && originsOf(props.project, props.file).length > 0));
const painting = ref(false);
const tracing = ref(false);
const roles = computed(() =>
  FILE_ROLES.map((value) => ({ value, label: t(`files.role_${value}`) })),
);

const BASE = '/api/v1/projects/{project_id}/files/{file_id}';
const ofFile = computed(() => ({
  path: { project_id: props.project.id, file_id: props.file.id },
}));
const ofVersion = computed(() => ({
  path: { ...ofFile.value.path, number: props.version.number },
}));

/** Which version is the good one, and why when nobody chose. */
const goodHint = computed(() => {
  const { good } = props.file;
  const current = currentOf(props.file);
  const same = current === props.version;
  if (good) return same ? t('files.good_this') : t('files.good_other', { number: good });
  return same ? t('files.good_last_this') : t('files.good_last_other', { number: current?.number });
});
function choose(good: boolean): void {
  if (busy.value) return;
  const number = good ? props.version.number : null;
  void run(async () => {
    emit('replaced', await unwrap(api.PUT(`${BASE}/good`, { params: ofFile.value, body: { number } })));
  });
}

/** Lay the object on another side. It turns at once, and its picture follows. */
function lay(side: number): void {
  if (busy.value) return;
  void run(async () => {
    emit('replaced', await unwrap(api.PUT(`${BASE}/versions/{number}/side`, { params: ofVersion.value, body: { side } })));
  });
}

type Task = 'comment' | 'file' | 'delete_version' | 'delete_file';
const task = ref<Task>();
const comment = ref('');
const name = ref('');
const role = ref<FileRole>('other');
const quantity = ref('1');
/** Only what is printed is a part of the object. */
const isPart = computed(() => ['mesh', 'sliced'].includes(role.value));

function start(next?: Task): void {
  task.value = next;
  error.value = undefined;
  comment.value = props.version.comment;
  name.value = props.file.name;
  role.value = props.file.role;
  quantity.value = String(props.file.quantity);
}

defineExpose({ start });

const menu = computed(() => [
  { label: t('files.edit_comment'), act: () => start('comment') },
  ...(isCurrent.value ? [] : [{ label: t('files.restore'), act: restore }]),
  { label: t('files.edit'), act: () => start('file') },
  ...(props.file.versions.length > 1
    ? [{ label: t('files.delete_version'), danger: true, act: () => start('delete_version') }]
    : []),
  { label: t('files.delete'), danger: true, act: () => start('delete_file') },
]);

/** `next` says what to show afterwards. */
async function change<T>(work: () => Promise<T>, next: (done: T) => [file?: ProjectFile, number?: number]): Promise<void> {
  let done: T | undefined;
  if (!(await run(async () => void (done = await work())))) return;
  task.value = undefined;
  emit('select', ...next(done as T));
  emit('changed');
}
const stay = (): [ProjectFile, number] => [props.file, props.version.number];

const save = () =>
  task.value === 'comment'
    ? change(async () => {
        await unwrap(
          api.PATCH(`${BASE}/versions/{number}`, {
            params: ofVersion.value,
            body: { comment: comment.value },
          }),
        );
      }, stay)
    : change(
        () =>
          unwrap(
            api.PATCH(BASE, {
              params: ofFile.value,
              body: { name: name.value, role: role.value, quantity: isPart.value ? Number(quantity.value) : 1 },
            }),
          ),
        stay,
      );

const restore = () =>
  change(
    () => unwrap(api.POST(`${BASE}/versions/{number}/restore`, { params: ofVersion.value })),
    (restored) => [props.file, restored.versions.at(-1)?.number],
  );

const remove = () =>
  task.value === 'delete_version'
    ? change(
        () => unwrap(api.DELETE(`${BASE}/versions/{number}`, { params: ofVersion.value })),
        () => [props.file],
      )
    : change(
        () => unwrap(api.DELETE(BASE, { params: ofFile.value })),
        () => [],
      );
</script>

<template>
  <div class="files">
    <section :aria-label="file.name">
      <div class="name">
        <h2><FileName :name="t('files.name_version', { name: file.name, number: version.number })" /></h2>
        <UiMenu v-if="canEdit" :label="t('files.menu', { name: file.name })" :items="menu" />
      </div>
      <UiNotice v-if="error && !task" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
      <p v-if="version.comment" class="comment">{{ version.comment }}</p>
      <UiCheck
        v-if="canEdit && file.versions.length > 1"
        class="good"
        :model-value="file.good === version.number"
        :label="t('files.good')"
        :hint="goodHint"
        @update:model-value="choose"
      />
      <slot name="compare" />
      <p v-if="since && told" role="status">{{ t(`compare.${told}`) }}</p>
    </section>

    <PrintedCard v-if="prints.length && !since" class="known" :prints="prints" :plates="plates" @see="emit('print', $event)" />
    <VersionDetails
      class="known"
      :class="{ comparing: since }"
      :project="project"
      :chosen="chosen"
      :since="since"
      :difference="difference"
      :shape="shown?.shape"
      @complete="emit('complete')"
    >
      <div v-if="shown && !shown.colored">
        <dt>{{ t('color.title') }}</dt>
        <dd>
          <button type="button" class="color" :disabled="!canEdit" @click="painting = true">
            <span :style="{ background: shown.color }" />
            {{ t(canEdit ? 'common.change' : 'color.shown') }}
          </button>
        </dd>
      </div>
      <div v-if="shown && canEdit">
        <dt>{{ t('side.title') }} <HelpTip topic="side" :subject="t('side.title')" /></dt>
        <dd class="origins">
          <button type="button" @click="lay(nextSide(version.side))">{{ t(version.side ? 'side.other' : 'side.next') }}</button>
          <button v-if="version.side" type="button" @click="lay(0)">{{ t('side.reset') }}</button>
        </dd>
      </div>
      <div v-if="origins.length || (canEdit && traceable)">
        <dt>{{ t('sources.row') }}</dt>
        <dd class="origins">
          <button
            v-for="origin in origins"
            :key="origin.file.id"
            type="button"
            @click="emit('select', origin.file, origin.version.number)"
          >
            <FileName :name="t('files.name_version', { name: origin.file.name, number: origin.version.number })" />
          </button>
          <button v-if="canEdit" type="button" @click="tracing = true">
            {{ t(origins.length ? 'common.change' : 'sources.choose') }}
          </button>
        </dd>
      </div>
    </VersionDetails>
    <!-- Its preview shows while it loads: without a word, the colours seem to get lost here. -->
    <p v-if="shown?.plain && preview" class="muted missing">{{ t('color.missing') }}</p>

    <!-- Without a shape to show, the preview is in its place already. -->
    <section v-if="plates.length && (!preview || formatOf(file.name))" class="plates" :aria-label="t(preview ? 'files.preview' : 'files.plates')">
      <h3>{{ t(preview ? 'files.preview' : 'files.plates') }}</h3>
      <ProjectPicture v-if="preview" class="preview" :project-id="project.id" :object="preview" />
      <PlateList
        v-else
        :project-id="project.id"
        :chosen="chosen"
        :plates="plates"
        :prints="prints"
        :current="plate"
        @select="emit('plate', $event)"
      />
    </section>

    <ColorDialog
      v-if="shown"
      v-model:open="painting"
      :project="project"
      :file="file"
      :shown="shown.color"
      @changed="emit('replaced', $event)"
    />
    <SourcesDialog
      v-model:open="tracing"
      :project="project"
      :chosen="chosen"
      @changed="emit('replaced', $event)"
    />
    <UiDialog
      :open="task === 'comment' || task === 'file'"
      :title="t(task === 'comment' ? 'files.edit_comment' : 'files.edit')"
      @update:open="start()"
    >
      <UiForm :submit="t('common.save')" :busy="busy" :error="error" @submit="save">
        <UiTextArea
          v-if="task === 'comment'"
          v-model="comment"
          :label="t('files.comment')"
          :hint="t('files.comment_hint')"
          maxlength="2000"
        />
        <template v-else>
          <UiField v-model="name" :label="t('files.name')" :hint="t('files.name_hint')" maxlength="255" required autocomplete="off" />
          <UiSelect v-model="role" :label="t('files.role')" :options="roles" />
          <UiField
            v-if="isPart"
            v-model="quantity"
            :label="t('files.quantity')"
            :hint="t('files.quantity_hint')"
            type="number"
            inputmode="numeric"
            min="0"
            max="999"
            required
          />
        </template>
      </UiForm>
    </UiDialog>

    <UiConfirm
      :open="task === 'delete_version' || task === 'delete_file'"
      :title="t(`files.${task === 'delete_version' ? 'delete_version' : 'delete'}_title`, { name: file.name, number: version.number })"
      :text="t(`files.${task === 'delete_version' ? 'delete_version' : 'delete'}_text`, file.versions.length)"
      :action="t('common.delete')"
      :busy="busy"
      :error="error"
      @update:open="start()"
      @confirm="remove"
    />
  </div>
</template>

<style scoped>
section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-3);
  min-width: 0;
}

/* Below the versions and the buttons, which matter more on a small screen */
.files {
  display: contents;
}

.known,
.missing {
  order: 1;
}

.missing {
  font-size: var(--text-sm);
}

.preview {
  max-width: 14rem;
}

/* What changed is then what matters: right under the object */
.known.comparing {
  order: 0;
}

.plates {
  order: 2;
}

@media (width >= 64rem) {
  .files {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: var(--space-4);
  }
}

.name {
  display: flex;
  align-items: start;
  justify-content: space-between;
  gap: var(--space-2);
  margin-right: calc(var(--space-3) * -1);
}

h2 {
  min-width: 0;
  padding-top: var(--space-2);
}

h3 {
  font-size: var(--text-md);
}

.comment {
  white-space: pre-line;
}

.good {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
  --surface-control: var(--surface-page);
}

.color {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
}

.color span {
  width: 1.25rem;
  height: 1.25rem;
  border: 1px solid var(--line-control);
  border-radius: 50%;
}

/* A long name goes to the next line: it would push the button below out of sight. */
.origins {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: end;
}
</style>
