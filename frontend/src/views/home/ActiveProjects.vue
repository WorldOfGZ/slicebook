<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { ProjectSummary } from '@/api/client';
import ProjectTiles from '@/components/ProjectTiles.vue';
import UiSection from '@/components/UiSection.vue';

/** The projects in progress: what the page is about. */
defineProps<{ projects: ProjectSummary[] }>();
const { t } = useI18n();
</script>

<template>
  <UiSection :title="t('home.active')">
    <template #action>
      <RouterLink to="/projects">{{ t('home.all') }}</RouterLink>
    </template>
    <ProjectTiles v-if="projects.length" class="tiles" :projects="projects" />
    <p v-else class="muted">{{ t('home.no_active') }}</p>
  </UiSection>
</template>

<style scoped>
/* Six on one line, from the smallest computer on. */
@media (width >= 64rem) {
  .tiles {
    --tile: 8rem;
    --tile-gap: var(--space-6);
  }
}

@media (width >= 90rem) {
  .tiles {
    --tile-gap: var(--space-10);
  }
}
</style>
