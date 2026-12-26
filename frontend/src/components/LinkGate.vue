<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type LinkInfo, unwrap } from '@/api/client';

import EntryLayout from './EntryLayout.vue';

/** Checks a one-time link before showing its page, so that nobody fills a form for nothing. */
const props = defineProps<{ secret: string; purpose: 'invite' | 'reset' }>();
const { t } = useI18n();
const { busy, error, run } = useAction();
const link = ref<LinkInfo>();
const valid = computed(() => link.value?.purpose === props.purpose);

void run(async () => {
  const body = { secret: props.secret || '-' };
  link.value = await unwrap(api.POST('/api/v1/links/read', { body }));
});
</script>

<template>
  <EntryLayout v-if="valid"><slot v-if="link" :username="link.username ?? ''" :contact="link.contact" :days="link.audit_days" /></EntryLayout>
  <EntryLayout v-else-if="!busy">
    <h1>{{ t('link.title') }}</h1>
    <p>{{ t(`errors.${error ?? 'link_unknown'}`) }}</p>
    <RouterLink to="/">{{ t('not_found.back') }}</RouterLink>
  </EntryLayout>
</template>
