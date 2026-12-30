<script setup lang="ts">
import { computed, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { useRoute, useRouter } from 'vue-router';

import { useAction } from '@/api/action';
import { api, type InstanceSettings, type ServerStorage, type Updates, unwrap } from '@/api/client';
import { changeSettings } from '@/api/settings';
import HelpTip from '@/components/HelpTip.vue';
import ReleasesDialog from '@/components/ReleasesDialog.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiField from '@/components/UiField.vue';
import UiForm from '@/components/UiForm.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { connection } from '@/browser';
import { useDates, useSizes } from '@/i18n/format';
import { useSession } from '@/stores/session';
import { isDevelopment } from '@/updates';

const { t } = useI18n();
const { moment } = useDates();
const size = useSizes();
const loading = useAction();
const saving = useAction();
const switching = useAction();
const session = useSession();
const settings = ref<InstanceSettings>();
const seenAddress = ref('');
const updates = ref<Updates>();
/** Whether the window that says what changed is open. */
const reading = ref(false);

async function load(): Promise<void> {
  await loading.run(async () => {
    const [answer, known] = await Promise.all([
      unwrap(api.GET('/api/v1/settings')),
      unwrap(api.GET('/api/v1/updates')),
    ]);
    seenAddress.value = answer.seen_address ?? '';
    settings.value = answer.settings;
    updates.value = known;
  });
}
const route = useRoute();
const router = useRouter();
void load().then(() => {
  // From a button that shares, greyed until then.
  if (route.query.allow !== 'sharing') return;
  if (settings.value && !settings.value.public_sharing) edit('sharing');
  void router.replace({ query: {} });
});

/** Apart from the settings, which do not wait for the disks. */
const storage = ref<ServerStorage>();
const measuring = useAction();
void measuring.run(async () => {
  storage.value = await unwrap(api.GET('/api/v1/settings/storage'));
});
const FOLDERS = ['data', 'library'] as const;
/** The room that is left is said once when both are on the same disk. */
function taken(folder: (typeof FOLDERS)[number]): string {
  if (!storage.value) return measuring.error.value ? '' : t('server.measuring');
  const { used, free, total } = storage.value[folder];
  if (free === null || total === null) return t('server.no_answer', { used: size(used) });
  if (folder === 'library' && storage.value.same_disk) return t('server.taken_together', { used: size(used) });
  return t('server.taken', { used: size(used), free: size(free), total: size(total) });
}
const filling = (folder: (typeof FOLDERS)[number]) =>
  !!storage.value?.[folder].low && !(folder === 'library' && storage.value.same_disk);

/** The setting whose window is open, and what is typed there. */
const editing = ref<'proxies' | 'public_address' | 'sharing' | 'contact' | 'audit_days' | 'trash_days' | 'max_upload'>();
const proxies = ref('');
const publicAddress = ref('');
const contact = ref('');
const auditDays = ref('');
const trashDays = ref('');
const maxUpload = ref('');

function edit(name?: typeof editing.value): void {
  editing.value = name;
  saving.error.value = undefined;
  proxies.value = settings.value?.trusted_proxies.join(', ') ?? '';
  publicAddress.value = settings.value?.public_address ?? '';
  contact.value = settings.value?.contact ?? '';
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

/** A shorter life erases more than what comes next. It is said before, next to the choice. */
const sooner = computed(() => {
  const { audit_days: audit = 0, trash_days: trash = 0 } = settings.value ?? {};
  if (editing.value === 'trash_days' && Number(trashDays.value) < trash) return { what: 'trash', count: Number(trashDays.value) };
  if (editing.value === 'audit_days' && Number(auditDays.value) < audit) return { what: 'audit', count: Number(auditDays.value) };
  return undefined;
});

/** A switch applies at once, without a window. */
const change = (action: typeof switching, what: Partial<InstanceSettings>) =>
  action.run(async () => {
    settings.value = await changeSettings(what);
    await session.load();
  });
const switchJournal = (on: boolean) => change(switching, { print_journal: on });

/** Allowing it opens a window, which says what it means. Stopping it does not wait. */
const stopping = useAction();
const sharing = computed(() => {
  const allowed = settings.value?.public_sharing;
  return allowed ? 'on' : allowed === false ? 'off' : 'unset';
});
const changeSharing = () =>
  sharing.value === 'on' ? change(stopping, { public_sharing: false }) : edit('sharing');

/** The first answer comes at once, or the reason why there is none. */
const asking = useAction();
async function askForUpdates(enabled: boolean): Promise<void> {
  await asking.run(async () => {
    await unwrap(api.PUT('/api/v1/updates', { body: { enabled } }));
    await Promise.all([load(), session.load()]);
  });
}
const PROBLEMS = ['unreachable', 'refused'];
const howItWent = computed(() => {
  const { enabled, problem, checked_at } = updates.value ?? {};
  if (!enabled) return t('updates.off');
  if (problem) return t(`updates.problem_${PROBLEMS.includes(problem) ? problem : 'unexpected'}`);
  return checked_at ? t('updates.checked', { date: moment(checked_at) }) : '';
});

/** What the window that is open changes, and nothing else. */
function typed(): Partial<InstanceSettings> {
  switch (editing.value) {
    case 'proxies':
      return { trusted_proxies: proxies.value.split(/[\s,;]+/).filter(Boolean) };
    case 'public_address':
      // People copy it from their browser, with a slash at the end.
      return { public_address: publicAddress.value.trim().replace(/\/+$/, '') || null };
    case 'sharing':
      return { public_sharing: true, contact: contact.value.trim() };
    case 'contact':
      return { contact: contact.value.trim() };
    case 'audit_days':
      return { audit_days: Number(auditDays.value) };
    case 'trash_days':
      return { trash_days: Number(trashDays.value) };
    case 'max_upload':
      return { max_upload_mb: Number(maxUpload.value) };
    default:
      return {};
  }
}

async function save(): Promise<void> {
  if (!(await saving.run(() => changeSettings(typed())))) return;
  // Read again: the address that the server sees depends on the proxies.
  await Promise.all([load(), session.load()]);
  edit();
}
</script>

<template>
  <UiSection :title="t('server.title')" :text="t('server.text')" rows>
    <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
    <template v-if="settings && updates">
      <UiSetting :name="t('server.version')" :action="t('updates.whats_new')" @act="reading = true">
        {{ isDevelopment(updates.installed) ? t('updates.development') : updates.installed }}
        <strong v-if="updates.available" class="available">{{ t('updates.title', { version: updates.available }) }}</strong>
      </UiSetting>
      <UiSetting :name="t('updates.setting')" :error="asking.error.value">
        <template #help><HelpTip topic="updates" :subject="t('updates.setting')" /></template>
        {{ howItWent }}
        <template #actions>
          <UiSwitch
            :model-value="!!updates.enabled"
            :label="t('updates.switch')"
            :disabled="asking.busy.value"
            @update:model-value="askForUpdates"
          />
        </template>
      </UiSetting>
      <UiSetting v-for="folder in FOLDERS" :key="folder" :name="t(`server.${folder}`)" :error="measuring.error.value">
        <template #help><HelpTip :topic="folder" :subject="t(`server.${folder}`)" /></template>
        {{ taken(folder) }}
        <UiStatus v-if="filling(folder)" class="full" kind="warning">{{ t('server.nearly_full') }}</UiStatus>
      </UiSetting>
      <UiSetting :name="t('server.connection')">
        <template #help><HelpTip topic="connection" :subject="t('server.connection')" /></template>
        {{ t(`server.connection_${connection()}`) }}
      </UiSetting>
      <UiSetting :name="t('server.public_address')" :action="t('common.change')" @act="edit('public_address')">
        <template #help><HelpTip topic="public_address" :subject="t('server.public_address')" /></template>
        {{ settings.public_address || t('server.no_public_address') }}
      </UiSetting>
      <UiSetting
        :name="t('server.sharing')"
        :action="t(sharing === 'on' ? 'server.sharing_stop' : 'server.sharing_allow')"
        :busy="stopping.busy.value"
        :error="stopping.error.value"
        @act="changeSharing"
      >
        <template #help><HelpTip topic="sharing" :subject="t('server.sharing')" /></template>
        {{ t(`server.sharing_${sharing}`) }}
      </UiSetting>
      <UiSetting :name="t('server.contact')" :action="t('common.change')" @act="edit('contact')">
        <template #help><HelpTip topic="contact" :subject="t('server.contact')" /></template>
        {{ settings.contact || t('server.no_contact') }}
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
    :title="t(`server.${editing === 'sharing' ? 'sharing_title' : (editing ?? 'proxies')}`)"
    :text="t(`help.${editing ?? 'proxies'}`)"
    @update:open="edit()"
  >
    <UiForm
      :submit="t(editing === 'sharing' ? 'server.sharing_yes' : 'common.save')"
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
        v-else-if="editing === 'contact' || editing === 'sharing'"
        v-model="contact"
        :label="t(editing === 'sharing' ? 'server.contact_optional' : 'server.contact')"
        :hint="t(editing === 'sharing' ? 'server.contact_where' : 'server.contact_hint')"
        autocomplete="off"
        maxlength="200"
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
      <UiStatus v-if="sooner" kind="warning" role="status">
        {{ t(`server.${sooner.what}_sooner`, { days: t('server.days', { count: sooner.count }) }) }}
      </UiStatus>
    </UiForm>
  </UiDialog>
  <ReleasesDialog v-if="reading" v-model:open="reading" />
</template>

<style scoped>
.available {
  display: block;
  color: var(--text);
}

/* On a line of its own */
.full {
  display: flex;
}
</style>
