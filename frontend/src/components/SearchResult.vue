<script setup lang="ts">
import type { SearchHit } from '@/api/client';
import { useDescription } from '@/search';

import FileName from './FileName.vue';
import ProjectPicture from './ProjectPicture.vue';

/** What was found: its picture, or the one of its project, its name and where it is. */
defineProps<{ hit: SearchHit }>();
const describe = useDescription();
</script>

<template>
  <span class="result">
    <ProjectPicture :project-id="hit.project_id" :object="hit.object" :photo-id="hit.cover" :framing="hit.cover_framing" />
    <span class="text">
      <strong><FileName :name="hit.title" /></strong>
      <span class="muted">{{ describe(hit) }}</span>
      <span v-if="hit.excerpt" class="muted excerpt">{{ hit.excerpt }}</span>
    </span>
  </span>
</template>

<style scoped>
.result {
  display: grid;
  grid-template-columns: 4rem minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
}

.text {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

.muted {
  font-size: var(--text-sm);
}

.excerpt {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
