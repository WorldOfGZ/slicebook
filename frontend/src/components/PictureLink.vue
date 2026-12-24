<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router';

import type { ObjectPicture } from '@/api/client';

import FileName from './FileName.vue';
import ProjectPicture from './ProjectPicture.vue';

/** A line of a list that leads somewhere: a picture, a name, and a few words about it. */
defineProps<{
  to: RouteLocationRaw;
  name: string;
  projectId: string;
  object: ObjectPicture | null;
  /** When there is no object to show. */
  photoId?: string;
}>();
</script>

<template>
  <RouterLink :to="to">
    <ProjectPicture :project-id="projectId" :object="object" :photo-id="photoId" />
    <span>
      <strong><FileName :name="name" /></strong>
      <span class="muted"><slot /></span>
    </span>
    <slot name="end" />
  </RouterLink>
</template>

<style scoped>
a {
  display: grid;
  grid-auto-columns: auto;
  grid-auto-flow: column;
  grid-template-columns: 4.5rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
  padding-block: var(--space-2);
  overflow-wrap: anywhere;
  text-decoration: none;
}

a:hover strong {
  text-decoration: underline;
  text-underline-offset: 0.2em;
}

strong,
.muted {
  display: block;
}

strong {
  font-weight: var(--weight-strong);
}

.muted {
  font-size: var(--text-sm);
}
</style>
