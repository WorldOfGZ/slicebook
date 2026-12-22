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
import UiSwitch from '@/components/UiSwitch.vue';
import { connection } from '@/browser';
import { useSession } from '@/stores/session';

const { t } = useI18n();
const loading = useAction();
const saving = useAction();
const switching = useAction();
const session = useSession();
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
const editing = ref<'proxies' | 'public_address' | 'audit_days' | 'trash_days' | 'max_upload'>();
const proxies = ref('');
const publicAddress = ref('');
const auditDays = ref('');
const trashDays = ref('');
const maxUpload = ref('');

function edit(name?: typeof editing.value): void {
  editing.value = name;
  saving.error.value = undefined;
  proxies.value = settings.value?.trusted_proxies.join(', ') ?? '';
  publicAddress.value = settings.value?.public_address ?? '';
  auditDays.value = String(settings.value?.audit_days);
  trashDays.value = String(settings.value?.trash_days);
  maxUpload.value = String(settings.value?.max_upload_mb);
}

// A value set through the API stays in the list, even if it is not one of ours.
const choices = (usual: number[], current = 30) =>
  [...new Set([...usual, current])]
    .sort((a, b) => a - b)
    .map((days) => ({ value: String(days), label: t('server.days', { count: days }) }));
const lifetimes = computed(() => choices([30, 90, 365], settings.value?.audit_days));
const trashLives = computed(() => choices([7, 30, 90], settings.value?.trash_days));

/** A switch applies at once, without a window. */
async function switchJournal(on: boolean): Promise<void> {
  const known = settings.value;
  if (!known) return;
  const body = { ...known, print_journal: on };
  await switching.run(async () => {
    settings.value = await unwrap(api.PUT('/api/v1/settings', { body }));
    await session.load();
  });
}

async function save(): Promise<void> {
  const body = {
    trusted_proxies: proxies.value.split(/[\s,;]+/).filter(Boolean),
    // People copy it from their browser, with a slash at the end.
    public_address: publicAddress.value.trim().replace(/\/+$/, '') || null,
    audit_days: Number(auditDays.value),
    trash_days: Number(trashDays.value),
    print_journal: settings.value?.print_journal ?? true,
    max_upload_mb: Number(maxUpload.value),
  };
  const done = await saving.run(() => unwrap(api.PUT('/api/v1/settings', { body })));
  if (!done) return;
  // Read again: the address that the server sees depends on the proxies.
  await Promise.all([load(), session.load()]);
  edit();
}
</script>

<template>
  <UiSection :title="t('server.title')" :text="t('server.text')" rows>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <template v-if="settings">
      <UiSetting :name="t('server.connection')">
        <template #help><HelpTip topic="connection" :subject="t('server.connection')" /></template>
        {{ t(`server.connection_${connection()}`) }}
      </UiSetting>
      <UiSetting :name="t('server.public_address')" :action="t('common.change')" @act="edit('public_address')">
        <template #help><HelpTip topic="public_address" :subject="t('server.public_address')" /></template>
        {{ settings.public_address || t('server.no_public_address') }}
      </UiSetting>
      <UiSetting :name="t('server.proxies')" :action="t('common.change')" @act="edit('proxies')">
        <template #help><HelpTip topic="proxies" :subject="t('server.proxies')" /></template>
        {{ settings.trusted_proxies.join(', ') || t('server.no_proxy') }}
      </UiSetting>
      <UiSetting :name="t('server.audit_days')" :action="t('common.change')" @act="edit('audit_days')">
        <template #help><HelpTip topic="audit_days" :subject="t('server.audit_days')" /></template>
        {{ t('server.days', { count: settings.audit_days }) }}
      </UiSetting>
      <UiSetting :name="t('server.trash_days')" :action="t('common.change')" @act="edit('trash_days')">
        <template #help><HelpTip topic="trash_days" :subject="t('server.trash_days')" /></template>
        {{ t('server.days', { count: settings.trash_days }) }}
      </UiSetting>
      <UiSetting :name="t('server.journal')" :error="switching.error.value">
        <template #help><HelpTip topic="journal" :subject="t('server.journal')" /></template>
        {{ t(settings.print_journal ? 'server.journal_on' : 'server.journal_off') }}
        <template #actions>
          <UiSwitch
            :model-value="settings.print_journal"
            :label="t('server.journal_switch')"
            :disabled="switching.busy.value"
            @update:model-value="switchJournal"
          />
        </template>
      </UiSetting>
      <UiSetting :name="t('server.max_upload')" :action="t('common.change')" @act="edit('max_upload')">
        <template #help><HelpTip topic="max_upload" :subject="t('server.max_upload')" /></template>
        {{ t('server.megabytes', { count: settings.max_upload_mb }) }}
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
      <UiField
        v-else-if="editing === 'public_address'"
        v-model="publicAddress"
        :label="t('server.address')"
        :hint="t('server.public_address_hint')"
        type="url"
        inputmode="url"
        pattern="https?://[^\s\/?#@]+\/*"
        autocomplete="off"
        spellcheck="false"
        maxlength="300"
      />
      <UiField
        v-else-if="editing === 'max_upload'"
        v-model="maxUpload"
        :label="t('server.max_upload_mb')"
        type="number"
        inputmode="numeric"
        min="1"
        max="100000"
        required
      />
      <UiSelect
        v-else-if="editing === 'trash_days'"
        v-model="trashDays"
        :label="t('server.lifetime')"
        :options="trashLives"
      />
      <UiSelect v-else v-model="auditDays" :label="t('server.lifetime')" :options="lifetimes" />
    </UiForm>
  </UiDialog>
</template>
