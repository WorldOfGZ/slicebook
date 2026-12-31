<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Print } from '@/api/client';

/** The photos of a print, whole in another tab. */
defineProps<{ projectId: string; print: Print; title: string }>();
const { t } = useI18n();
</script>

<template>
  <span v-if="print.photos.length" class="photos">
    <a
      v-for="photo in print.photos"
      :key="photo"
      :href="`/api/v1/projects/${projectId}/photos/${photo}/content`"
      target="_blank"
    >
      <img
        :src="`/api/v1/projects/${projectId}/photos/${photo}/preview`"
        :alt="t('prints.photo_of', { title })"
        loading="lazy"
      />
    </a>
  </span>
</template>

<style scoped>
.photos {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-1);
}

img {
  display: block;
  width: 5rem;
  height: 5rem;
  border-radius: var(--radius-sm);
  object-fit: cover;
}
</style>
