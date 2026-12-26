<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Planned, type Project, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import { useSession } from '@/stores/session';

import type { Chosen } from './files';

/** Puts what is shown on the list of what is to be printed, and says how many times it is there. */
const props = defineProps<{ project: Project; chosen: Chosen; /** When the file has several. */ plate?: number }>();
const emit = defineEmits<{ added: [line: Planned] }>();
const { t } = useI18n();
const session = useSession();
const { busy, error, run } = useAction();

const line = computed(() =>
  props.project.planned.find(
    ({ version, plate }) =>
      version.file_id === props.chosen.file.id &&
      version.number === props.chosen.version.number &&
      (plate ?? undefined) === props.plate,
  ),
);

const add = () =>
  run(async () => {
    const added = await unwrap(
      api.POST('/api/v1/projects/{project_id}/planned', {
        params: { path: { project_id: props.project.id } },
        body: {
          version: { file_id: props.chosen.file.id, number: props.chosen.version.number },
          plate: props.plate ?? null,
          copies: 1,
        },
      }),
    );
    // The page that shows it has no other reason to be in the menu.
    session.planned = true;
    emit('added', added);
  });
</script>

<template>
  <div>
    <UiButton :busy="busy" @click="add">{{ t('planned.add') }}</UiButton>
    <p role="status" class="muted">
      <template v-if="line">
        {{ t('planned.there', line.copies) }}
        <RouterLink to="/prints/planned">{{ t('planned.see') }}</RouterLink>
      </template>
    </p>
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
  </div>
</template>

<style scoped>
div {
  display: grid;
  align-content: start;
}

.muted {
  font-size: var(--text-sm);
}

.muted:not(:empty) {
  margin-top: var(--space-1);
}

.error {
  color: var(--danger);
}
</style>
