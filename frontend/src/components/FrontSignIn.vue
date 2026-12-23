<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue';
import { useI18n } from 'vue-i18n';

import { isTyping } from '@/leaving';
import { useSession } from '@/stores/session';

import UiButton from './UiButton.vue';
import UiDialog from './UiDialog.vue';

/**
 * Says that the sign-in in front of Slicebook has ended, such as Cloudflare Access or Authelia. The
 * page is loaded again, or another tab opens when someone is typing: nothing they wrote is lost.
 * Only there while it is needed, or it would open under the window that is there already.
 */
const { t } = useI18n();
const session = useSession();
const typing = isTyping();

const reload = () => window.location.reload();

/** Back from the other tab: go on if it worked. */
function onReturn(): void {
  if (document.visibilityState === 'visible') void session.load();
}
onMounted(() => document.addEventListener('visibilitychange', onReturn));
onBeforeUnmount(() => document.removeEventListener('visibilitychange', onReturn));
</script>

<template>
  <UiDialog
    open
    :title="t('front.title')"
    :text="t(typing ? 'front.text_typing' : 'front.text')"
    @update:open="session.postpone()"
  >
    <template #actions>
      <UiButton @click="session.postpone()">{{ t('front.later') }}</UiButton>
      <UiButton v-if="typing" variant="primary" href="/" target="_blank">{{ t('front.sign_in') }}</UiButton>
      <UiButton v-else variant="primary" @click="reload">{{ t('front.sign_in') }}</UiButton>
    </template>
  </UiDialog>
</template>
