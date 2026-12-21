<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type InstanceSettings, unwrap } from '@/api/client';
import HelpTip from '@/components/HelpTip.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiSetting from '@/components/UiSetting.vue';

const { t } = useI18n();
const loading = useAction();
const saving = useAction();
const settings = ref<InstanceSettings>();
const seenAddress = ref('');

async function load(): Promise<void> {
  await loading.run(async () => {
    const answer = await unwrap(api.GET('/api/v1/settings'));
    seenAddress.value = answer.seen_address ?? '';
    settings.value = answer.settings;
  });
}
void load();

/** The setting whose window is open, and what is typed there. */
const editing = ref<'proxies' | 'audit_days'>();
const proxies = ref('');
const auditDays = ref('');

function edit(name?: typeof editing.value): void {
  editing.value = name;
  saving.error.value = undefined;
  proxies.value = settings.value?.trusted_proxies.join(', ') ?? '';
  auditDays.value = String(settings.value?.audit_days);
}

// A value set through the API stays in the list, even if it is not one of ours.
const lifetimes = computed(() =>
  [...new Set([30, 90, 365, settings.value?.audit_days ?? 90])]
    .sort((a, b) => a - b)
    .map((days) => ({ value: String(days), label: t('server.days', { count: days }) })),
);

async function save(): Promise<void> {
  const body = {
    trusted_proxies: proxies.value.split(/[\s,;]+/).filter(Boolean),
    audit_days: Number(auditDays.value),
  };
  const done = await saving.run(() => unwrap(api.PUT('/api/v1/settings', { body })));
  if (!done) return;
  // Read again: the address that the server sees depends on the proxies.
  await load();
  edit();
}
</script>

<template>
  <UiSection :title="t('server.title')" :text="t('server.text')" rows>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <template v-if="settings">
      <UiSetting :name="t('server.proxies')" :action="t('common.change')" @act="edit('proxies')">
        <template #help><HelpTip topic="proxies" :subject="t('server.proxies')" /></template>
        {{ settings.trusted_proxies.join(', ') || t('server.no_proxy') }}
      </UiSetting>
      <UiSetting :name="t('server.audit_days')" :action="t('common.change')" @act="edit('audit_days')">
        <template #help><HelpTip topic="audit_days" :subject="t('server.audit_days')" /></template>
        {{ t('server.days', { count: settings.audit_days }) }}
      </UiSetting>
    </template>
  </UiSection>

  <UiDialog
    :open="!!editing"
    :title="t(`server.${editing ?? 'proxies'}`)"
    :text="t(`help.${editing ?? 'proxies'}`)"
    @update:open="edit()"
  >
    <UiForm
      :submit="t('common.save')"
      :busy="saving.busy.value"
      :error="saving.error.value"
      @submit="save"
    >
      <UiField
        v-if="editing === 'proxies'"
        v-model="proxies"
        :label="t('server.addresses')"
        :hint="t('server.proxies_hint', { address: seenAddress })"
        autocomplete="off"
        spellcheck="false"
      />
      <UiSelect v-else v-model="auditDays" :label="t('server.lifetime')" :options="lifetimes" />
    </UiForm>
  </UiDialog>
</template>
