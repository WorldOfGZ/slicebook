<script setup lang="ts">
import { computed } from 'vue';

import type { ObjectPicture } from '@/api/client';
import { framed } from '@/framing';

import UiPlate from './UiPlate.vue';

/** A photo that came with a 3MF. */
export interface FilePhoto {
  file_id: string;
  number: number;
  photo: number;
}

/**
 * What stands for a project or a version: its object, a photo, or the empty plate its object will
 * stand on. Decorative: the title is always next to it.
 */
const props = defineProps<{
  projectId?: string;
  /** The whole address, for an object that is in no project yet. */
  src?: string;
  object?: ObjectPicture | null;
  photoId?: string | null;
  /** What is shown of a photo of another shape, from 0 to 100. */
  framing?: number;
  filePhoto?: FilePhoto;
  /** Part of the width that the object takes, from 0 to 1, to keep several at the same scale. */
  share?: number;
  full?: boolean;
  /** It is needed at once, wherever it is. */
  eager?: boolean;
}>();

const address = computed(() => {
  if (props.src) return props.src;
  const project = `/api/v1/projects/${props.projectId}`;
  const { object, photoId, filePhoto } = props;
  if (object) {
    // The tag changes with the picture, so that the browser does not show an old one.
    const query = object.plate ? `plate=${object.plate}` : `tag=${object.picture?.tag}`;
    return `${project}/files/${object.file_id}/versions/${object.number}/picture?${query}`;
  }
  if (filePhoto) {
    const { file_id, number, photo } = filePhoto;
    return `${project}/files/${file_id}/versions/${number}/picture?photo=${photo}`;
  }
  return photoId && `${project}/photos/${photoId}/${props.full ? 'content' : 'preview'}`;
});
const look = computed(() => {
  if (props.object?.picture) return { width: `${(props.share ?? 1) * 100}%` };
  return props.object ? {} : framed(props.framing);
});
</script>

<template>
  <div class="picture" :class="{ full, photo: !object && (photoId || filePhoto), drawn: object || src }">
    <img v-if="address" :src="address" alt="" :style="look" :loading="full || eager ? 'eager' : 'lazy'" draggable="false" />
    <UiPlate v-else />
  </div>
</template>

<style scoped>
.picture {
  display: grid;
  /* A photo of another shape is cut to this one, and does not cover the title below. */
  grid-template: minmax(0, 1fr) / minmax(0, 1fr);
  place-items: center;
  aspect-ratio: 4 / 3;
  min-height: 0;
}

.photo img {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-md);
  object-fit: cover;
}

.drawn img {
  max-height: 100%;
  object-fit: contain;
}

.full {
  grid-template: auto / auto;
  aspect-ratio: auto;
}

.full img {
  width: auto;
  height: auto;
  max-height: 60dvh;
}
</style>
