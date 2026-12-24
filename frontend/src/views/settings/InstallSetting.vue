<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import UiSetting from '@/components/UiSetting.vue';
import { install, installing } from '@/install';

/** Slicebook as an application of this device, or how to get there with this browser. */
const { t } = useI18n();
</script>

<template>
  <UiSetting
    :name="t('install.title')"
    :action="installing === 'offered' ? t('install.act') : undefined"
    @act="install"
  >
    {{ t(`install.${installing}`) }}
  </UiSetting>
</template>
