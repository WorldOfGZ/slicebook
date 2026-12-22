<script setup lang="ts">
import { computed } from 'vue';
import { useI18n } from 'vue-i18n';

import type { ProjectFile } from '@/api/client';
import ProjectPicture from '@/components/ProjectPicture.vue';
import UiBand from '@/components/UiBand.vue';
import { useDates } from '@/i18n/format';

import { pictureOf } from './files';

/** The versions of a file side by side, the last one at the end. */
const props = defineProps<{ projectId: string; file: ProjectFile; current: number }>();
const emit = defineEmits<{ select: [number: number] }>();
const { t } = useI18n();
const { day } = useDates();

/** All versions, or none, so that their texts stay aligned. */
const drawn = computed(() => props.file.versions.some((version) => pictureOf({ file: props.file, version })));
</script>

<template>
  <UiBand
    v-slot="{ item: version }"
    :label="t('files.versions_of', { name: file.name })"
    :items="file.versions"
    :key-of="({ number }) => number"
    :current="current"
    @select="emit('select', $event.number)"
  >
    <ProjectPicture v-if="drawn" class="drawing" :project-id="projectId" :object="pictureOf({ file, version })" />
    <strong>{{ t('files.version', { number: version.number }) }}</strong>
    <span v-if="version.comment" class="comment">{{ version.comment }}</span>
    <span class="muted">{{ day(version.created_at) }}</span>
  </UiBand>
</template>

<style scoped>
.drawing {
  width: 7rem;
}

.comment {
  display: -webkit-box;
  overflow: hidden;
  font-size: var(--text-sm);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

@media (width >= 64rem) {
  .drawing {
    grid-row: 1 / -1;
    width: 8rem;
  }
}
</style>
