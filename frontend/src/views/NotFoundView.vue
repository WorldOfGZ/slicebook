<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiEmpty from '@/components/UiEmpty.vue';

const { t } = useI18n();
</script>

<template>
  <UiEmpty :title="t('not_found.title')" :text="t('not_found.text')">
    <RouterLink to="/">{{ t('not_found.back') }}</RouterLink>
  </UiEmpty>
</template>
