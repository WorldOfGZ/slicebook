<script setup lang="ts">
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import { useSession } from '@/stores/session';

/** Asked once, to an administrator: nothing goes out of the server before a yes. */
const { t } = useI18n();
const session = useSession();
const { busy, error, run } = useAction();

const answer = (enabled: boolean) =>
  run(async () => {
    await unwrap(api.PUT('/api/v1/updates', { body: { enabled } }));
    await session.load();
  });
</script>

<template>
  <section :aria-label="t('updates.question')">
    <div>
      <h2>{{ t('updates.question') }}</h2>
      <p>{{ t('updates.question_text') }}</p>
    </div>
    <div class="actions">
      <UiButton :busy="busy" @click="answer(true)">{{ t('updates.yes') }}</UiButton>
      <UiButton variant="quiet" :busy="busy" @click="answer(false)">{{ t('updates.no') }}</UiButton>
    </div>
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
  </section>
</template>

<style scoped>
section {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4) var(--space-8);
  padding: var(--space-4) var(--space-6);
  border-radius: var(--radius-md);
  background: var(--surface-raised);
  --surface-control: var(--surface-page);
}

p {
  max-width: 44rem;
  margin-top: var(--space-1);
  color: var(--text-muted);
  font-size: var(--text-sm);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
