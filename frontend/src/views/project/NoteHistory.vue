<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Note, type OldNote, unwrap } from '@/api/client';
import MarkdownText from '@/components/MarkdownText.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiNotice from '@/components/UiNotice.vue';
import { useDates } from '@/i18n/format';

/** What a note said before each change, to read it again or to go back to it. */
const props = defineProps<{ projectId: string }>();
/** The note whose history is open. */
const note = defineModel<Note>();
const emit = defineEmits<{ changed: [] }>();
const { t } = useI18n();
const { moment } = useDates();
const { busy, error, run } = useAction();

const HISTORY = '/api/v1/projects/{project_id}/notes/{note_id}/history';
const pathOf = ({ id }: Note) => ({ project_id: props.projectId, note_id: id });

const versions = ref<OldNote[]>();
const chosen = ref<string>();
const shown = computed(() => versions.value?.find(({ id }) => id === chosen.value));
const clearing = ref(false);
watch(
  note,
  (now) => {
    versions.value = chosen.value = undefined;
    clearing.value = false;
    if (!now) return;
    void run(async () => {
      const found = await unwrap(api.GET(HISTORY, { params: { path: pathOf(now) } }));
      if (note.value !== now) return;
      versions.value = found;
      chosen.value = found[0]?.id;
    });
  },
);

async function finish(work: (now: Note) => Promise<unknown>): Promise<void> {
  const now = note.value;
  if (!now || !(await run(() => work(now)))) return;
  note.value = undefined;
  emit('changed');
}
const restore = (old: OldNote) =>
  finish((now) => unwrap(api.POST(`${HISTORY}/{old_id}/restore`, { params: { path: { ...pathOf(now), old_id: old.id } } })));

function askToClear(): void {
  error.value = undefined;
  clearing.value = true;
}
const clear = () => finish((now) => unwrap(api.DELETE(HISTORY, { params: { path: pathOf(now) } })));
</script>

<template>
  <UiDialog :open="!!note" :title="t('notes.history_of', { title: note?.title })" wide @update:open="note = undefined">
    <UiNotice v-if="error && !clearing" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <div v-if="versions" class="history">
      <ul>
        <li v-for="old in versions" :key="old.id">
          <button type="button" :aria-current="old.id === chosen || undefined" @click="chosen = old.id">
            {{ moment(old.written_at) }}
            <span v-if="old.title !== note?.title" class="muted">{{ old.title }}</span>
          </button>
        </li>
      </ul>
      <article v-if="shown" :key="shown.id" tabindex="0" :aria-label="moment(shown.written_at)">
        <MarkdownText v-if="shown.content" :text="shown.content" />
        <p v-else class="muted">{{ t('notes.blank') }}</p>
      </article>
    </div>
    <template v-if="shown" #actions>
      <UiButton variant="danger-quiet" :busy="busy" @click="askToClear">{{ t('notes.clear') }}</UiButton>
      <UiButton variant="primary" :busy="busy" @click="restore(shown)">{{ t('files.restore') }}</UiButton>
    </template>
  </UiDialog>
  <UiConfirm
    v-model:open="clearing"
    :title="t('notes.clear_title', { title: note?.title })"
    :text="t('notes.clear_text')"
    :action="t('notes.clear')"
    :busy="busy"
    :error="error"
    @confirm="clear"
  />
</template>

<style scoped>
.history {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-4);
}

ul {
  display: grid;
  align-content: start;
  /* The text under it stays in sight. */
  max-height: 11rem;
  margin: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 0;
  list-style: none;
}

li button {
  display: grid;
  align-content: center;
  width: 100%;
  min-height: var(--touch);
  padding: var(--space-2) var(--space-3);
  border: 0;
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
  background: none;
  text-align: left;
  cursor: pointer;
}

li button:hover {
  background: var(--surface-hover);
}

li button[aria-current] {
  box-shadow: inset 4px 0 0 var(--action);
  font-weight: var(--weight-strong);
}

li button:focus-visible {
  outline-offset: -2px;
}

li .muted {
  overflow-wrap: anywhere;
  font-size: var(--text-sm);
  font-weight: normal;
}

article {
  max-height: min(28rem, 45dvh);
  overflow-y: auto;
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--surface-page);
}

@media (width >= 40rem) {
  .history {
    grid-template-columns: 14rem minmax(0, 1fr);
  }

  ul {
    max-height: min(28rem, 45dvh);
  }
}
</style>
