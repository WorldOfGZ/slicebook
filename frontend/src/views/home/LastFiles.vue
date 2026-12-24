<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { RecentFile } from '@/api/client';
import PictureLink from '@/components/PictureLink.vue';
import UiSection from '@/components/UiSection.vue';
import { useDates, useMeasures } from '@/i18n/format';

/** The last files, one line each. */
defineProps<{ files: RecentFile[] }>();
const { t } = useI18n();
const { day } = useDates();
const { money } = useMeasures();

/** The cost of a sliced file, for those who follow it. */
const about = ({ project, created_at, cost }: RecentFile) =>
  [project, day(created_at), cost && t('cost.short', { price: money(cost.total, cost.currency) })].filter(Boolean).join(', ');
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
          :to="addressOf(file)"
          :name="t('files.name_version', { name: file.name, number: file.number })"
          :project-id="file.project_id"
          :object="file.object"
        >
          {{ about(file) }}
        </PictureLink>
      </li>
    </ul>
  </UiSection>
</template>

<style scoped>
ul {
  display: grid;
  /* Two columns where there is room, at the same width as the last prints. */
  grid-template-columns: repeat(auto-fill, minmax(min(100%, max(30rem, 50% - var(--space-12))), 1fr));
  column-gap: var(--space-12);
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

li {
  border-top: 1px solid var(--line);
}
</style>
