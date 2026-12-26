<script setup lang="ts">
import { computed, ref } from 'vue';
import { I18nT, useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, unwrap } from '@/api/client';
import { SENDERS } from '@/slicers';
import { usePreferences } from '@/stores/preferences';

import UiButton from './UiButton.vue';
import UiNotice from './UiNotice.vue';
import UiSecret from './UiSecret.vue';
import UiSelect from './UiSelect.vue';

/** What to do in a slicer so that it sends its files here, with the words that it shows. */
const props = defineProps<{
  /** The token to give it, when it is made already. */
  secret?: string;
}>();
const { t } = useI18n();
const preferences = usePreferences();
const { busy, error, run } = useAction();

/** The address of this page is one that this computer reaches. */
const address = `${window.location.origin}/s/send`;
const slicers = SENDERS.map(({ id, name }) => ({ value: id, label: name }));
const id = ref(preferences.slicers.find((own) => SENDERS.some((one) => one.id === own)) ?? SENDERS[0].id);
const slicer = computed(() => SENDERS.find((one) => one.id === id.value) ?? SENDERS[0]);

/** One for each slicer, so that each can be revoked alone. They are gone with the window. */
const made = ref<Record<string, string>>({});
const key = computed(() => props.secret ?? made.value[id.value]);

async function make(): Promise<void> {
  const { id: own, name } = slicer.value;
  // Without an end: a slicer that stops one day, months later, would not say why.
  const body = { name, scope: 'send' as const, days: null, project_id: null };
  await run(async () => {
    made.value[own] = (await unwrap(api.POST('/api/v1/me/tokens', { body }))).secret;
  });
}
</script>

<template>
  <UiSelect v-model="id" :label="t('from_slicer.slicer')" :options="slicers" />
  <UiNotice v-if="slicer.limit" :kind="slicer.limit === 'orca' ? 'neutral' : 'warning'">{{ t(`from_slicer.limit.${slicer.limit}`) }}</UiNotice>
  <ol>
    <li>
      <I18nT :keypath="`from_slicer.open.${slicer.steps}`" tag="p" scope="global">
        <template #connection><strong>{{ t(`from_slicer.connection.${slicer.steps}`) }}</strong></template>
      </I18nT>
    </li>
    <li><p>{{ t(`from_slicer.name.${slicer.steps}`) }}</p></li>
    <li>
      <I18nT keypath="from_slicer.host" tag="p" scope="global">
        <template #type><strong>{{ t('from_slicer.host_type') }}</strong></template>
        <template #host><strong>{{ slicer.host }}</strong></template>
      </I18nT>
      <UiSecret :label="t('from_slicer.address')" :value="address" :lines="1" />
      <template v-if="key">
        <UiSecret :label="t('from_slicer.key')" :value="key" />
        <p class="muted">{{ t('from_slicer.key_once') }}</p>
      </template>
      <div v-else class="key">
        <strong>{{ t('from_slicer.key') }}</strong>
        <I18nT keypath="from_slicer.key_text" tag="p" class="muted" scope="global">
          <template #tokens><RouterLink to="/settings/tokens">{{ t('tokens.title') }}</RouterLink></template>
        </I18nT>
        <p v-if="error" class="error" role="alert">{{ t(`errors.${error}`) }}</p>
        <div><UiButton variant="primary" :busy="busy" @click="make">{{ t('from_slicer.make_key') }}</UiButton></div>
      </div>
    </li>
    <li>
      <I18nT keypath="from_slicer.try" tag="p" scope="global">
        <template #test><strong>{{ t(`from_slicer.test.${slicer.says}`) }}</strong></template>
        <template #ok><strong>{{ t('from_slicer.ok') }}</strong></template>
      </I18nT>
    </li>
    <li>
      <I18nT keypath="from_slicer.use" tag="p" scope="global">
        <template #start><strong>{{ t(`from_slicer.start.${slicer.steps}`) }}</strong></template>
        <template #upload><strong>{{ t(`from_slicer.upload.${slicer.says}`) }}</strong></template>
        <template #refused><strong>{{ t(`from_slicer.refused.${slicer.says}`) }}</strong></template>
      </I18nT>
      <I18nT keypath="from_slicer.after" tag="p" scope="global">
        <template #to_sort><strong>{{ t('waiting.title') }}</strong></template>
      </I18nT>
    </li>
  </ol>
</template>

<style scoped>
ol {
  display: grid;
  gap: var(--space-4);
  margin: 0;
  padding-left: var(--space-6);
}

li {
  padding-left: var(--space-1);
}

li::marker {
  font-weight: var(--weight-strong);
}

li > * + *,
.key > * + * {
  margin-top: var(--space-3);
}

strong {
  font-weight: var(--weight-strong);
}

.key > strong,
.muted {
  font-size: var(--text-sm);
}
</style>
