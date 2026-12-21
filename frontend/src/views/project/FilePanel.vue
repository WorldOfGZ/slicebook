<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, FILE_ROLES, type FileRole, type Project, type ProjectFile, unwrap, type Version } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiTextArea from '@/components/UiTextArea.vue';
import { useDates, useSizes } from '@/i18n/format';

/** The version shown, what can be done with it, and the other files of the project. */
const props = defineProps<{ project: Project; file: ProjectFile; version: Version }>();
const emit = defineEmits<{ changed: []; select: [file?: ProjectFile, number?: number]; add: [] }>();
const { t } = useI18n();
const { moment } = useDates();
const size = useSizes();
const { busy, error, run } = useAction();

const canEdit = computed(() => props.project.role !== 'viewer');
const isCurrent = computed(() => props.version === props.file.versions.at(-1));
const others = computed(() => props.project.files.filter((one) => one.id !== props.file.id));
const twin = computed(() =>
  props.file.versions.find(
    (one) => one.sha256 === props.version.sha256 && one.number !== props.version.number,
  ),
);
const sender = computed(() => (props.project.members.length > 1 ? props.version.author : null));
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

type Task = 'comment' | 'file' | 'delete_version' | 'delete_file';
const task = ref<Task>();
const comment = ref('');
const name = ref('');
const role = ref<FileRole>('other');

function start(next?: Task): void {
  task.value = next;
  error.value = undefined;
  comment.value = props.version.comment;
  name.value = props.file.name;
  role.value = props.file.role;
}

const menu = computed(() => [
  { label: t('files.edit_comment'), act: () => start('comment') },
  ...(isCurrent.value ? [] : [{ label: t('files.restore'), act: restore }]),
  { label: t('files.edit'), act: () => start('file') },
  ...(props.file.versions.length > 1
    ? [{ label: t('files.delete_version'), danger: true, act: () => start('delete_version') }]
    : []),
  { label: t('files.delete'), danger: true, act: () => start('delete_file') },
]);

async function change(work: () => Promise<unknown>, next?: ProjectFile): Promise<void> {
  if (!(await run(work))) return;
  task.value = undefined;
  emit('select', next);
  emit('changed');
}

const save = () =>
  task.value === 'comment'
    ? change(async () => {
        await unwrap(
          api.PATCH(`${BASE}/versions/{number}`, {
            params: ofVersion.value,
            body: { comment: comment.value },
          }),
        );
      }, props.file)
    : change(
        () =>
          unwrap(
            api.PATCH(BASE, {
              params: ofFile.value,
              body: { name: name.value, role: role.value },
            }),
          ),
        props.file,
      );

const restore = () =>
  change(
    () => unwrap(api.POST(`${BASE}/versions/{number}/restore`, { params: ofVersion.value })),
    props.file,
  );

const remove = () =>
  task.value === 'delete_version'
    ? change(
        () => unwrap(api.DELETE(`${BASE}/versions/{number}`, { params: ofVersion.value })),
        props.file,
      )
    : change(() => unwrap(api.DELETE(BASE, { params: ofFile.value })));
</script>

<template>
  <div class="files">
    <section :aria-label="file.name">
      <div class="name">
        <h2>{{ t('files.name_version', { name: file.name, number: version.number }) }}</h2>
        <UiMenu v-if="canEdit" :label="t('files.menu', { name: file.name })" :items="menu" />
      </div>
      <UiNotice v-if="error && !task" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
      <p v-if="version.comment" class="comment">{{ version.comment }}</p>
    </section>

    <dl>
      <div><dt>{{ t('files.role') }}</dt><dd>{{ t(`files.role_${file.role}`) }}</dd></div>
      <div><dt>{{ t('files.size') }}</dt><dd>{{ size(version.size) }}</dd></div>
      <div><dt>{{ t('files.sent') }}</dt><dd>{{ moment(version.created_at) }}</dd></div>
      <div v-if="sender"><dt>{{ t('files.sender') }}</dt><dd>{{ sender }}</dd></div>
      <div v-if="twin"><dt>{{ t('files.content') }}</dt><dd>{{ t('files.same_as', { number: twin.number }) }}</dd></div>
      <div><dt>{{ t('files.hash') }}</dt><dd><code>{{ version.sha256 }}</code></dd></div>
    </dl>

    <section v-if="others.length || canEdit" class="others" :aria-label="t('files.others')">
      <h3 v-if="others.length">{{ t('files.others') }}</h3>
      <ul v-if="others.length">
        <li v-for="other in others" :key="other.id">
          <button type="button" @click="emit('select', other)">
            <strong>{{ t('files.name_version', { name: other.name, number: other.versions.at(-1)?.number }) }}</strong>
            <span class="muted">{{ [t(`files.role_${other.role}`), size(other.versions.at(-1)?.size ?? 0)].join(', ') }}</span>
          </button>
        </li>
      </ul>
      <UiButton v-if="canEdit" @click="emit('add')">{{ t('files.add') }}</UiButton>
    </section>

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

dl {
  order: 1;
}

.others {
  order: 2;
}

@media (width >= 64rem) {
  .files {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: var(--space-4);
  }

  .others {
    margin-top: var(--space-4);
  }

  .others > .button {
    justify-self: start;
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

dl {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
  margin: 0;
  font-size: var(--text-sm);
}

dl div {
  display: flex;
  justify-content: space-between;
  gap: var(--space-4);
}

dt {
  flex: none;
  color: var(--text-muted);
}

dd {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  font-weight: var(--weight-strong);
  text-align: right;
  text-overflow: ellipsis;
}

code {
  font-family: var(--font-mono);
  font-weight: normal;
  white-space: nowrap;
  user-select: all;
}

ul {
  display: grid;
  gap: var(--space-1);
  margin: 0;
  padding: 0;
  list-style: none;
}

li button {
  display: grid;
  width: calc(100% + 2 * var(--space-3));
  margin-inline: calc(var(--space-3) * -1);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: var(--radius-sm);
  background: none;
  text-align: left;
  cursor: pointer;
}

li button:hover {
  background: var(--surface-hover);
}

li strong {
  font-weight: var(--weight-strong);
}

li .muted {
  font-size: var(--text-sm);
}
</style>
