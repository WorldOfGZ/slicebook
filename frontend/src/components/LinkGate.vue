<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';

import UiEmpty from './UiEmpty.vue';

/** Checks a one-time link before showing its page, so that nobody fills a form for nothing. */
const props = defineProps<{ secret: string; purpose: 'invite' | 'reset' }>();
const { t } = useI18n();
const { busy, error, run } = useAction();
const link = ref<{ purpose: string; username: string | null }>();
const valid = computed(() => link.value?.purpose === props.purpose);

void run(async () => {
  const body = { secret: props.secret || '-' };
  link.value = await unwrap(api.POST('/api/v1/links/read', { body }));
});
</script>

<template>
  <section v-if="valid" class="page"><slot :username="link?.username ?? ''" /></section>
  <UiEmpty
    v-else-if="!busy"
    :title="t('link.title')"
    :text="t(`errors.${error ?? 'link_unknown'}`)"
  >
    <RouterLink to="/">{{ t('not_found.back') }}</RouterLink>
  </UiEmpty>
</template>
