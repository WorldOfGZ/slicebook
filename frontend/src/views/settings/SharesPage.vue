<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Share, unwrap } from '@/api/client';
import ShareList from '@/components/ShareList.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';

/** Every public link to one's projects, in one place: what is open to the world. */
const { t } = useI18n();
const { error, run } = useAction();
const shares = ref<Share[]>();

const load = () =>
  run(async () => {
    shares.value = await unwrap(api.GET('/api/v1/shares'));
  });
void load();
</script>

<template>
  <UiSection :title="t('shares.title')" :text="t('shares.text')">
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <ShareList v-if="shares" :shares="shares" with-project @changed="load" />
  </UiSection>
</template>
