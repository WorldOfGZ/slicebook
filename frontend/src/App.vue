<script setup lang="ts">
import { computed, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import AppNav from '@/components/AppNav.vue';
import PreferencesBar from '@/components/PreferencesBar.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import { useSession } from '@/stores/session';
import { isPlainHttp } from '@/browser';

const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const session = useSession();

const signedIn = computed(() => session.state === 'signed_in');
const unreachable = computed(() => session.error && !session.state);

async function retry(): Promise<void> {
  await session.load();
  if (session.state) await router.replace({ path: route.path, query: route.query, force: true });
}

// The session may end on the server at any time: go and sign in, then come back.
watch(
  () => session.state,
  (now, before) => {
    if (before === 'signed_in' && now === 'signed_out') {
      void router.replace({ path: route.fullPath, force: true });
    }
  },
);
</script>

<template>
  <AppNav v-if="signedIn" />
  <header v-else class="stranger">
    <span class="wordmark">slicebook</span>
    <PreferencesBar compact />
  </header>
  <main>
    <UiNotice v-if="session.isAdmin && isPlainHttp()" kind="warning">
      {{ t('app.plain_http') }}
    </UiNotice>
    <UiEmpty v-if="unreachable" :title="t('app.unreachable')" :text="t(`errors.${session.error}`)">
      <UiButton variant="primary" :busy="session.busy" @click="retry">
        {{ t('common.retry') }}
      </UiButton>
    </UiEmpty>
    <RouterView v-else />
  </main>
</template>

<style>
#app {
  --gutter: max(var(--space-4), env(safe-area-inset-left));

  display: grid;
  grid-template-rows: auto 1fr;
  min-height: 100dvh;
  /* Windows and help open after the page, and must cover all of it, navigation included. */
  isolation: isolate;
}

#app > main {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  min-width: 0;
  padding: var(--space-6) var(--gutter);
}

.wordmark {
  font-size: var(--text-lg);
  font-weight: 700;
  font-stretch: var(--stretch-display);
  letter-spacing: -0.02em;
}

.stranger {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0 var(--space-3);
  padding: var(--space-2) var(--gutter) 0;
}

@media (width >= 64rem) {
  #app {
    --gutter: var(--space-10);
  }
}
</style>
