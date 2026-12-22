<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type SignedInBrowser, unwrap } from '@/api/client';
import UiButton from '@/components/UiButton.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiRows from '@/components/UiRows.vue';
import { useDates } from '@/i18n/format';

/** The browsers where one is signed in. The server only knows dates about them. */
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { day, moment } = useDates();
const { busy, error, run } = useAction();

const all = ref<SignedInBrowser[]>([]);
async function load(): Promise<void> {
  const found = await unwrap(api.GET('/api/v1/me/sessions'));
  // This one first, then the last used.
  all.value = [...found.filter(({ here }) => here), ...found.filter(({ here }) => !here)];
}
watch(open, (now) => now && run(load));

const nameOf = (one: SignedInBrowser) => t(one.here ? 'browsers.here' : 'browsers.other', { day: day(one.opened_at) });
const others = computed(() => all.value.some(({ here }) => !here));

const close = (one: SignedInBrowser) =>
  run(async () => {
    await unwrap(api.DELETE('/api/v1/me/sessions/{session_id}', { params: { path: { session_id: one.id } } }));
    await load();
  });
const closeOthers = () =>
  run(async () => {
    await unwrap(api.DELETE('/api/v1/me/other-sessions'));
    await load();
  });
</script>

<template>
  <UiDialog v-model:open="open" :title="t('browsers.title')" :text="t('browsers.text')">
    <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
    <UiRows :rows="all" empty="">
      <template #default="{ row }">
        <strong>{{ nameOf(row) }}</strong>
        <span class="muted">{{ t('browsers.used', { moment: moment(row.last_used_at) }) }}</span>
        <span class="muted">{{ t(row.kept ? 'browsers.kept' : 'browsers.not_kept') }}</span>
      </template>
      <template #actions="{ row }">
        <UiButton
          v-if="!row.here"
          :busy="busy"
          :aria-label="t('common.action_on', { action: t('browsers.close'), subject: nameOf(row) })"
          @click="close(row)"
        >
          {{ t('browsers.close') }}
        </UiButton>
      </template>
    </UiRows>
    <template v-if="others" #actions>
      <UiButton :busy="busy" @click="closeOthers">{{ t('browsers.close_others') }}</UiButton>
    </template>
  </UiDialog>
</template>

<style scoped>
.error {
  color: var(--danger);
  font-weight: var(--weight-strong);
}
</style>
