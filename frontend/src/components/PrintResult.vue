<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import type { Print } from '@/api/client';

import UiStatus from './UiStatus.vue';

/** How a print went, in a word and a colour. */
defineProps<{ result: Print['result'] }>();
const { t } = useI18n();

const KINDS = { success: 'success', partial: 'warning', failed: 'danger' } as const;
</script>

<template>
  <UiStatus :kind="KINDS[result]">{{ t(`prints.${result}`) }}</UiStatus>
</template>
