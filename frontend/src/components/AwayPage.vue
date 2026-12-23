<script setup lang="ts">
import { ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { ask } from '@/reach';

import UiButton from './UiButton.vue';
import UiPlate from './UiPlate.vue';

/** What takes the whole screen while Slicebook cannot be reached: nothing on the plate. */
defineProps<{ titleId?: string }>();
const { t } = useI18n();

/** Only for who pressed the button. It is also asked by itself, and nothing moves then. */
const busy = ref(false);
async function retry(): Promise<void> {
  busy.value = true;
  await ask();
  busy.value = false;
}
</script>

<template>
  <div class="away">
    <span class="wordmark">slicebook</span>
    <div class="middle">
      <UiPlate class="plate" />
      <h1 :id="titleId">{{ t('away.title') }}</h1>
      <p>{{ t('away.text') }}</p>
      <UiButton variant="primary" :busy="busy" @click="retry">{{ t('common.retry') }}</UiButton>
      <p class="note">{{ t('away.note') }}</p>
    </div>
  </div>
</template>

<style scoped>
.away {
  display: grid;
  grid-template-rows: auto 1fr;
  min-height: 100dvh;
  padding: max(var(--space-4), env(safe-area-inset-top)) var(--gutter) max(var(--space-6), env(safe-area-inset-bottom));
}

.middle {
  display: grid;
  align-content: center;
  justify-items: center;
  gap: var(--space-4);
  /* A little above the middle, where the eye looks for it. */
  padding-block: var(--space-6) 8dvh;
  text-align: center;
}

.plate {
  width: min(30rem, 86%);
  margin-bottom: var(--space-2);
}

p {
  max-width: 26rem;
  color: var(--text-muted);
  text-wrap: pretty;
}

.note {
  font-size: var(--text-sm);
}

@media (height < 40rem) {
  .middle {
    padding-block: 0;
  }
}

/* A phone on its side: the words matter more than the plate. */
@media (height < 28rem) {
  .middle {
    gap: var(--space-2);
  }

  .plate {
    width: 40dvh;
    margin: 0;
  }

  p {
    max-width: 40rem;
  }
}
</style>
