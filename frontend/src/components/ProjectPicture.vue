<script setup lang="ts">
import { computed } from 'vue';

import type { ObjectPicture } from '@/api/client';
import { framed } from '@/framing';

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
  projectId: string;
  object?: ObjectPicture | null;
  photoId?: string | null;
  /** What is shown of a photo of another shape, from 0 to 100. */
  framing?: number;
  filePhoto?: FilePhoto;
  /** Part of the width that the object takes, from 0 to 1, to keep several at the same scale. */
  share?: number;
  full?: boolean;
}>();

const address = computed(() => {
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

/** Lines of the plate, seen from the angle of every object. */
const LINES = [1, 2, 3, 4, 5].flatMap((step) => {
  const x = 100 - step * 15;
  const y = 10 + step * 8.66;
  return [`M${x} ${y} l90 51.96`, `M${200 - x} ${y} l-90 51.96`];
});
</script>

<template>
  <div class="picture" :class="{ full, photo: !object && (photoId || filePhoto), drawn: object }">
    <img v-if="address" :src="address" alt="" :style="look" :loading="full ? 'eager' : 'lazy'" draggable="false" />
    <svg v-else viewBox="0 0 200 126" aria-hidden="true">
      <path class="plate" d="M100 10 190 61.96 100 113.92 10 61.96z" />
      <path v-for="line in LINES" :key="line" :d="line" />
    </svg>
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

svg {
  width: 100%;
  max-width: 34rem;
  fill: none;
  stroke: var(--line);
}

path {
  vector-effect: non-scaling-stroke;
}

.plate {
  stroke: var(--line-control);
}
</style>
