<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Note, type Project, unwrap } from '@/api/client';
import MarkdownText from '@/components/MarkdownText.vue';
import NoteEditor from '@/components/NoteEditor.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiSection from '@/components/UiSection.vue';

import NoteHistory from './NoteHistory.vue';

const props = defineProps<{ project: Project; editable: boolean }>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const saving = useAction();
const removal = useAction();

const writing = ref(false);
const preview = ref(false);
/** What was typed comes back after the window was closed by mistake, until it is saved. */
const draft = ref<{ note?: Note; title: string; content: string }>({ title: '', content: '' });

function write(note?: Note): void {
  const { note: before, title, content } = draft.value;
  const typed = title !== (before?.title ?? '') || content !== (before?.content ?? '');
  if (before?.id !== note?.id || !typed) {
    draft.value = { note, title: note?.title ?? '', content: note?.content ?? '' };
  }
  saving.error.value = undefined;
  preview.value = false;
  writing.value = true;
}

async function save(): Promise<void> {
  const { note, title, content } = draft.value;
  const project = { project_id: props.project.id };
  const done = await saving.run(() =>
    note
      ? unwrap(
          api.PUT('/api/v1/projects/{project_id}/notes/{note_id}', {
            params: { path: { ...project, note_id: note.id } },
            body: { title, content, revision: note.revision },
          }),
        )
      : unwrap(
          api.POST('/api/v1/projects/{project_id}/notes', {
            params: { path: project },
            body: { title, content },
          }),
        ),
  );
  if (!done) return;
  draft.value = { title: '', content: '' };
  writing.value = false;
  emit('changed');
}

const condemned = ref<Note>();

async function remove(): Promise<void> {
  const note = condemned.value;
  if (!note) return;
  const path = { project_id: props.project.id, note_id: note.id };
  const done = await removal.run(() =>
    unwrap(api.DELETE('/api/v1/projects/{project_id}/notes/{note_id}', { params: { path } })),
  );
  if (!done) return;
  condemned.value = undefined;
  emit('changed');
}

/** The note whose old versions are open. */
const past = ref<Note>();

const actions = (note: Note) => [
  { label: t('common.change'), act: () => write(note) },
  // Only once there is one: most notes are written in one go.
  ...(note.older ? [{ label: t('notes.history'), act: () => (past.value = note) }] : []),
  {
    label: t('common.delete'),
    danger: true,
    act: () => {
      removal.error.value = undefined;
      condemned.value = note;
    },
  },
];
</script>

<template>
  <UiSection v-if="editable || project.notes.length" :title="t('notes.title')">
    <template v-if="editable" #action>
      <UiButton @click="write()">{{ t('notes.new') }}</UiButton>
    </template>
    <p v-if="!project.notes.length" class="muted">{{ t('notes.empty') }}</p>
    <article v-for="note in project.notes" :key="note.id">
      <header>
        <h3>{{ note.title }}</h3>
        <UiMenu v-if="editable" :label="t('notes.menu', { title: note.title })" :items="actions(note)" />
      </header>
      <MarkdownText :text="note.content" />
    </article>
  </UiSection>

  <UiDialog v-model:open="writing" :title="t(draft.note ? 'notes.edit' : 'notes.new')" wide>
    <UiForm
      :submit="t('common.save')"
      :busy="saving.busy.value"
      :error="saving.error.value"
      @submit="save"
    >
      <UiField v-model="draft.title" :label="t('notes.name')" maxlength="120" required autocomplete="off" />
      <NoteEditor
        v-model="draft.content"
        :label="t('notes.content')"
        :hint="t('notes.content_hint')"
        :previewed="preview"
        maxlength="200000"
      />
      <template #actions>
        <UiButton class="switch" @click="preview = !preview">{{ t(preview ? 'notes.write' : 'notes.preview') }}</UiButton>
      </template>
    </UiForm>
  </UiDialog>

  <NoteHistory v-model="past" :project-id="project.id" @changed="emit('changed')" />

  <UiConfirm
    :open="!!condemned"
    :title="t('notes.delete_title', { title: condemned?.title })"
    :text="t('notes.delete_text')"
    :action="t('common.delete')"
    :busy="removal.busy.value"
    :error="removal.error.value"
    @update:open="condemned = undefined"
    @confirm="remove"
  />
</template>

<style scoped>
article {
  padding-top: var(--space-3);
  border-top: 1px solid var(--line);
}

header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  min-height: var(--touch);
  margin-right: calc(var(--space-3) * -1);
}

h3 {
  font-size: var(--text-md);
}

/* The text and its preview are then side by side. */
@media (width >= 64rem) {
  .switch {
    display: none;
  }
}
</style>
