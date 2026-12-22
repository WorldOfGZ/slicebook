<script setup lang="ts">
import { ref, watchEffect } from 'vue';
import { useI18n } from 'vue-i18n';

import UiButton from '@/components/UiButton.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';

import { type ErrorCode, open, type PublicView, Refused, unlock } from './link';
import SharedProject from './SharedProject.vue';

/** What someone sees who was given a link: the project, or that the link leads nowhere. */
const { t } = useI18n();

const state = ref<'loading' | 'missing' | 'locked' | 'failed' | 'shown'>('loading');
const view = ref<PublicView>();
const password = ref('');
const busy = ref(false);
const error = ref<ErrorCode>();

const codeOf = (cause: unknown): ErrorCode => (cause instanceof Refused ? cause.code : 'internal');

async function load(): Promise<void> {
  try {
    view.value = await open();
    state.value = 'shown';
  } catch (cause) {
    const code = codeOf(cause);
    if (code === 'password_required') state.value = 'locked';
    else state.value = code === 'not_found' ? 'missing' : 'failed';
  }
}
void load();

async function send(): Promise<void> {
  busy.value = true;
  error.value = undefined;
  try {
    await unlock(password.value);
    await load();
  } catch (cause) {
    error.value = codeOf(cause);
  } finally {
    busy.value = false;
  }
}

watchEffect(() => {
  const titles = {
    loading: '',
    missing: t('share.missing_title'),
    locked: t('share.locked_title'),
    failed: t('share.failed_title'),
    shown: view.value?.title ?? '',
  };
  document.title = [titles[state.value], 'Slicebook'].filter(Boolean).join(' - ');
});
</script>

<template>
  <SharedProject v-if="state === 'shown' && view" :view="view" />
  <main v-else-if="state !== 'loading'" class="notice">
    <h1>{{ t(`share.${state}_title`) }}</h1>
    <p>{{ t(`share.${state}_text`) }}</p>
    <UiForm v-if="state === 'locked'" :submit="t('share.open')" :busy="busy" :error="error" @submit="send">
      <UiField v-model="password" :label="t('share.password')" type="password" required autocomplete="off" />
    </UiForm>
    <div v-if="state === 'failed'"><UiButton @click="load">{{ t('common.retry') }}</UiButton></div>
  </main>
</template>

<style scoped>
.notice {
  display: grid;
  align-content: center;
  gap: var(--space-3);
  max-width: 34rem;
  min-height: 100dvh;
  margin-inline: auto;
  padding: var(--space-6) var(--space-4);
}

.notice > p {
  color: var(--text-muted);
}
</style>
