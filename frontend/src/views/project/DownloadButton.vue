<script setup lang="ts">
import { watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import type { Project } from '@/api/client';
import { isPlain } from '@/browser';
import UiButton from '@/components/UiButton.vue';

import { downloadVersion } from './download';
import { type Chosen, contentOf } from './files';

/** Downloads what is shown. When the server cannot give it, the page stays and says why. */
const props = defineProps<{ project: Project; chosen: Chosen; variant?: 'primary' | 'secondary' }>();
const { t } = useI18n();
const { busy, error, run } = useAction();
watch(
  () => [props.chosen.file.id, props.chosen.version.number],
  () => (error.value = undefined),
);

function take(event: MouseEvent): void {
  if (!isPlain(event)) return;
  event.preventDefault();
  void run(() => downloadVersion(props.project, props.chosen));
}
</script>

<template>
  <div class="download">
    <UiButton :variant="variant" :href="contentOf(project, chosen)" :busy="busy" @click="take">
      {{ t('common.download') }}
    </UiButton>
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
  </div>
</template>

<style scoped>
.download {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--space-2);
}

.error {
  color: var(--danger);
}
</style>
