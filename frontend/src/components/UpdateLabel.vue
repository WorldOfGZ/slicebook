<script setup lang="ts">
import { defineAsyncComponent, ref, watchEffect } from 'vue';
import { useI18n } from 'vue-i18n';

import { usePreferences } from '@/stores/preferences';
import { useSession } from '@/stores/session';
import { useNews } from '@/updates';

import UiButton from './UiButton.vue';

/** A new version, or what the last update brought. Only for administrators, and until they read it. */
const ReleasesDialog = defineAsyncComponent(() => import('./ReleasesDialog.vue'));
const { t } = useI18n();
const session = useSession();
const preferences = usePreferences();
const news = useNews();
const open = ref(false);

// Someone who has just arrived did not miss anything.
watchEffect(() => {
  const { installed, available } = session.version ?? {};
  if (installed && !available && preferences.news === null) preferences.setNews(installed);
});
</script>

<template>
  <!-- The window outlives the label, which goes away as soon as it opens. -->
  <span class="news">
    <UiButton v-if="news" aria-haspopup="dialog" @click="open = true">
      {{ t(`updates.${news.kind}`, { version: news.version }) }}
    </UiButton>
    <ReleasesDialog v-if="open" v-model:open="open" />
  </span>
</template>

<style scoped>
.news {
  --button-side: var(--space-4);

  font-size: var(--text-sm);
}
</style>
