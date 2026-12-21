<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type InstanceSettings, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';

const { t } = useI18n();
const loading = useAction();
const saving = useAction();
const loaded = ref(false);
const saved = ref(false);
const seenAddress = ref('');
const proxies = ref('');
const auditDays = ref('90');

// A value set through the API stays in the list, even if it is not one of ours.
const lifetimes = computed(() =>
  [...new Set([30, 90, 365, Number(auditDays.value)])]
    .sort((a, b) => a - b)
    .map((days) => ({ value: String(days), label: t('server.days', { count: days }) })),
);

function show(settings: InstanceSettings): void {
  proxies.value = settings.trusted_proxies.join(', ');
  auditDays.value = String(settings.audit_days);
}

async function load(): Promise<void> {
  loaded.value = await loading.run(async () => {
    const answer = await unwrap(api.GET('/api/v1/settings'));
    seenAddress.value = answer.seen_address ?? '';
    show(answer.settings);
  });
}
void load();

async function save(): Promise<void> {
  const body = {
    trusted_proxies: proxies.value.split(/[\s,;]+/).filter(Boolean),
    audit_days: Number(auditDays.value),
  };
  saved.value = await saving.run(async () => {
    show(await unwrap(api.PUT('/api/v1/settings', { body })));
  });
  if (saved.value) await load();
}
</script>

<template>
  <UiSection :title="t('server.title')" :text="t('server.text')">
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <UiForm
      v-if="loaded"
      :submit="t('common.save')"
      :busy="saving.busy.value"
      :error="saving.error.value"
      @submit="save"
    >
      <UiField
        v-model="proxies"
        :label="t('server.proxies')"
        :hint="t('server.proxies_hint', { address: seenAddress })"
        autocomplete="off"
        spellcheck="false"
      >
        <template #help><HelpTip topic="proxies" :subject="t('server.proxies')" /></template>
      </UiField>
      <UiSelect v-model="auditDays" :label="t('server.audit_days')" :options="lifetimes">
        <template #help><HelpTip topic="audit_days" :subject="t('server.audit_days')" /></template>
      </UiSelect>
    </UiForm>
    <UiNotice v-if="saved" kind="success" role="status">{{ t('common.saved') }}</UiNotice>
  </UiSection>
</template>
