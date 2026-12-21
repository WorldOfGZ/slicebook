<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { api, ApiFailure, type ErrorCode, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiStatus from '@/components/UiStatus.vue';

const { t } = useI18n();

const state = ref<'checking' | 'ready' | 'unavailable'>('checking');
const failure = ref<ErrorCode>();
const kind = computed(
  () => ({ checking: 'neutral', ready: 'success', unavailable: 'danger' })[state.value] as 'neutral',
);

async function check(): Promise<void> {
  state.value = 'checking';
  failure.value = undefined;
  try {
    await unwrap(api.GET('/api/v1/health'));
    state.value = 'ready';
  } catch (error) {
    failure.value = error instanceof ApiFailure ? error.code : 'internal';
    state.value = 'unavailable';
  }
}
void check();
</script>

<template>
  <section class="home">
    <h1>{{ t('home.title') }}</h1>
    <p v-if="!failure">{{ t('home.text') }}</p>
    <p v-else>{{ t(`errors.${failure}`) }}</p>
    <div role="status">
      <UiStatus :kind="kind">{{ t(`home.${state}`) }}</UiStatus>
    </div>
    <UiButton v-if="failure" variant="primary" @click="check">{{ t('common.retry') }}</UiButton>
  </section>
</template>

<style scoped>
.home {
  display: grid;
  justify-items: start;
  gap: var(--space-4);
  max-width: 34rem;
}

.home p {
  color: var(--text-muted);
}
</style>
