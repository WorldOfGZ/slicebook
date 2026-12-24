<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ProjectSummary, RecentFile } from '@/api/client';
import PictureLink from '@/components/PictureLink.vue';
import UiButton from '@/components/UiButton.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates, useMeasures } from '@/i18n/format';
import { useSession } from '@/stores/session';

/** The last files, one line each. A sliced one has the button that writes a print down. */
const props = defineProps<{ files: RecentFile[]; projects: ProjectSummary[] }>();
const { t } = useI18n();
const { day } = useDates();
const { money } = useMeasures();
const session = useSession();

const canWrite = computed(() => session.journal !== 'off');
/** The cost of a sliced file, for those who follow it. */
const about = ({ project, created_at, cost }: RecentFile) =>
  [project, day(created_at), cost && t('cost.short', { price: money(cost.total, cost.currency) })].filter(Boolean).join(', ');
/** Whether the caller may write in the project of a file. */
const editable = (file: RecentFile) =>
  props.projects.some(({ id, role }) => id === file.project_id && role !== 'viewer');
const addressOf = ({ project_id, file_id }: RecentFile) => ({
  path: `/projects/${project_id}`,
  query: { file: file_id },
});
</script>

<template>
  <UiSection :title="t('home.files')">
    <ul>
      <li v-for="file in files" :key="file.file_id">
        <PictureLink
          class="file"
          :to="addressOf(file)"
          :name="t('files.name_version', { name: file.name, number: file.number })"
          :project-id="file.project_id"
          :object="file.object"
        >
          {{ about(file) }}
        </PictureLink>
        <UiButton
          v-if="canWrite && file.role === 'sliced' && editable(file)"
          :aria-label="t('common.action_on', { action: t('prints.write'), subject: file.name })"
          @click="$router.push({ ...addressOf(file), query: { file: file.file_id, print: 'new' } })"
        >
          {{ t('prints.write') }}
        </UiButton>
      </li>
    </ul>
  </UiSection>
</template>

<style scoped>
ul {
  display: grid;
  /* Two columns where there is room, like the last prints. */
  grid-template-columns: repeat(auto-fill, minmax(min(100%, max(24rem, 50% - var(--space-12))), 1fr));
  column-gap: var(--space-12);
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  --button-side: var(--space-4);

  display: flex;
  align-items: center;
  gap: var(--space-2);
  border-top: 1px solid var(--line);
}

.file {
  flex: 1;
}
</style>
