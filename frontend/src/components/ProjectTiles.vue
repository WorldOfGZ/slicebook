<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { ProjectSummary } from '@/api/client';
import { useSizes } from '@/i18n/format';

import ProjectPicture from './ProjectPicture.vue';

/** Projects as the objects they make. */
const props = defineProps<{
  projects: ProjectSummary[];
  shareOf?: (project: ProjectSummary) => number;
  /** What each one takes on the disks, by its identifier, when that is what one looks at. */
  sizes?: Record<string, number>;
}>();
const { t } = useI18n();
const size = useSizes();

function describe({ id, files, version, status }: ProjectSummary): string {
  const content = version ? t('library.version', { number: version }) : t('library.files', files);
  return [content, ...(props.sizes ? [size(props.sizes[id] ?? 0)] : []), t(`status.${status}`)].join(', ');
}
</script>

<template>
  <ul :style="{ '--count': projects.length }">
    <li v-for="project in projects" :key="project.id">
      <RouterLink :to="`/projects/${project.id}`">
        <ProjectPicture
          :project-id="project.id"
          :object="project.object"
          :photo-id="project.cover"
          :framing="project.cover_framing"
          :share="shareOf?.(project)"
        />
        <strong>{{ project.title }}</strong>
        <span class="muted">{{ describe(project) }}</span>
      </RouterLink>
    </li>
  </ul>
</template>

<style scoped>
ul {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(9.5rem, 100%), 1fr));
  gap: var(--space-8) var(--space-4);
  margin: 0;
  padding: 0;
  list-style: none;
}

a {
  display: grid;
  border-radius: var(--radius-md);
  text-decoration: none;
}

strong {
  margin-top: var(--space-3);
  font-weight: var(--weight-title);
  line-height: 1.3;
}

a:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

.muted {
  font-size: var(--text-sm);
}

@media (width >= 40rem) {
  ul {
    /* They share the width, and a few of them only grow so far. */
    grid-template-columns: repeat(auto-fit, minmax(var(--tile, 16rem), 1fr));
    gap: var(--space-12) var(--tile-gap, var(--space-10));
    max-width: calc(var(--count) * var(--tile-most, 20rem));
  }

  strong {
    font-size: var(--text-lg);
  }
}
</style>
