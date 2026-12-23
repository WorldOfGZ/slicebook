<script setup lang="ts">
import { computed, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import AppNav from '@/components/AppNav.vue';
import AwayCover from '@/components/AwayCover.vue';
import ConfirmPassword from '@/components/ConfirmPassword.vue';
import FrontSignIn from '@/components/FrontSignIn.vue';
import PreferencesBar from '@/components/PreferencesBar.vue';
import UiEmpty from '@/components/UiEmpty.vue';
import UiButton from '@/components/UiButton.vue';
import { isLate } from '@/fresh';
import { wouldLose } from '@/leaving';
import { away, watchReach } from '@/reach';
import { useSession } from '@/stores/session';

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

/** The page on screen, which starts again with another number. */
const visit = ref(0);
onScopeDispose(watchReach());
// Back after a while: what was on screen may have changed, unless someone was in the middle of something.
watch(away, (now) => {
  if (now) return;
  if (!session.state) return void retry();
  if (wouldLose()) return;
  // The server was updated meanwhile.
  if (isLate()) return window.location.reload();
  visit.value += 1;
  void session.load();
});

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
    <UiEmpty v-if="unreachable" :title="t('app.unreachable')" :text="t(`errors.${session.error}`)">
      <UiButton variant="primary" :busy="session.busy" @click="retry">
        {{ t('common.retry') }}
      </UiButton>
    </UiEmpty>
    <RouterView v-else :key="visit" />
  </main>
  <ConfirmPassword v-if="session.confirming" />
  <FrontSignIn v-if="session.front" />
  <AwayCover v-if="away" />
</template>

<style>
#app {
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

.stranger {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0 var(--space-3);
  padding: var(--space-2) var(--gutter) 0;
}
</style>
