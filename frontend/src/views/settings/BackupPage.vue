<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Backups, type LibraryCheck, unwrap } from '@/api/client';
import { changeSettings } from '@/api/settings';
import { saveFile } from '@/browser';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiProgress from '@/components/UiProgress.vue';
import UiRows from '@/components/UiRows.vue';
import UiSection from '@/components/UiSection.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import UiSwitch from '@/components/UiSwitch.vue';
import { useDates, useSizes } from '@/i18n/format';

import PoorerFiles from './PoorerFiles.vue';

/** What protects from a disk that dies and from a hand that slips. */
const { t, n } = useI18n();
const { moment } = useDates();
const size = useSizes();

const backups = ref<Backups>();
const last = computed(() => backups.value?.copies[0]);
const copying = useAction();
const switching = useAction();
const copied = ref(false);

const check = ref<LibraryCheck>();
const checking = useAction();
const running = computed(() => check.value?.running);
const damaged = computed(() =>
  (check.value?.last?.damaged ?? []).map((file) => ({ ...file, id: file.path })),
);
/** By their size: that is what takes time. An empty library is over before it starts. */
const share = computed(() => {
  const { size: read = 0, total_size: total = 0 } = running.value ?? {};
  return total ? read / total : 0;
});

/** The check goes on by itself on the server: look again until it is over. */
const PACE = 1000;
let again = 0;
function follow(now: LibraryCheck): void {
  clearTimeout(again);
  check.value = now;
  if (now.running) again = window.setTimeout(look, PACE);
}
const look = () => checking.run(async () => follow(await unwrap(api.GET('/api/v1/library/check'))));
onBeforeUnmount(() => clearTimeout(again));

const loading = useAction();
void loading.run(async () => {
  const [known, now] = await Promise.all([
    unwrap(api.GET('/api/v1/backups')),
    unwrap(api.GET('/api/v1/library/check')),
  ]);
  backups.value = known;
  follow(now);
});

async function copy(): Promise<void> {
  copied.value = await copying.run(async () => {
    backups.value = await unwrap(api.POST('/api/v1/backups'));
  });
}
/** In the page rather than by an address: the server asks for the password first, and says why it refuses. */
const taking = useAction();
async function take(name: string): Promise<void> {
  await taking.run(async () => {
    const params = { path: { name } };
    saveFile(name, await unwrap(api.POST('/api/v1/backups/{name}/download', { params, parseAs: 'blob' })));
  });
}
/** A switch applies at once, without a window. */
async function switchDaily(on: boolean): Promise<void> {
  copied.value = false;
  await switching.run(async () => {
    await changeSettings({ daily_copy: on });
    backups.value = await unwrap(api.GET('/api/v1/backups'));
  });
}

const start = () => checking.run(async () => follow(await unwrap(api.POST('/api/v1/library/check'))));
const stop = () => checking.run(async () => follow(await unwrap(api.DELETE('/api/v1/library/check'))));
</script>

<template>
  <UiNotice v-if="loading.error.value" kind="danger">{{ t(`errors.${loading.error.value}`) }}</UiNotice>
  <template v-if="backups && check">
    <UiSection :title="t('backup.title')" :text="t('backup.text')" rows>
      <template #action>
        <UiButton :busy="copying.busy.value" @click="copy">{{ t('backup.now') }}</UiButton>
      </template>
      <UiSetting :name="t('backup.daily')" :error="switching.error.value ?? copying.error.value">
        <template #help><HelpTip topic="backup" :subject="t('backup.daily')" /></template>
        <UiStatus v-if="copied" kind="success">{{ t('backup.done') }}</UiStatus>
        <UiStatus v-else-if="backups.problem" kind="danger">{{ t('backup.failed') }} {{ t(`errors.${backups.problem}`) }}</UiStatus>
        {{ last ? t('backup.kept', backups.copies.length) : t('backup.none') }}
        <template v-if="last && !backups.daily">{{ t('backup.going') }}</template>
        <template #actions>
          <UiSwitch
            :model-value="backups.daily"
            :label="t('backup.switch')"
            :disabled="switching.busy.value"
            @update:model-value="switchDaily"
          />
        </template>
      </UiSetting>
      <UiSetting
        v-if="last"
        :name="t('backup.latest')"
        :action="t('common.download')"
        :busy="taking.busy.value"
        :error="taking.error.value"
        @act="take(last.name)"
      >
        {{ t('backup.last', { date: moment(last.made_at), size: size(last.size) }) }} {{ t('backup.precious') }}
      </UiSetting>
    </UiSection>

    <UiSection :title="t('check.title')" :text="t('check.text')">
      <template #action>
        <UiButton v-if="!running" @click="start">{{ t('check.start') }}</UiButton>
      </template>
      <UiNotice v-if="checking.error.value ?? check.problem" kind="danger" role="alert">
        {{ t('check.failed') }} {{ t(`errors.${checking.error.value ?? check.problem}`) }}
      </UiNotice>
      <div v-if="running" class="running">
        <p>
          {{ t('check.running', { files: n(running.files), total: n(running.total_files) }, running.total_files) }}
          <span class="muted">{{ t('check.read', { size: size(running.size), total: size(running.total_size) }) }}</span>
        </p>
        <UiButton @click="stop">{{ t('check.stop') }}</UiButton>
        <UiProgress :label="t('check.title')" :value="share" />
      </div>
      <template v-else-if="check.last">
        <div role="status">
          <UiStatus :kind="damaged.length ? 'danger' : 'success'">
            {{ damaged.length ? t('check.damaged', damaged.length) : t('check.intact', { n: n(check.last.files) }, check.last.files) }}
          </UiStatus>
          <p class="muted">{{ t('check.date', { date: moment(check.last.ended_at) }) }}</p>
        </div>
        <template v-if="damaged.length">
          <p>{{ t('check.repair') }}</p>
          <UiRows :rows="damaged" empty="">
            <template #default="{ row }">
              <strong class="path">{{ row.path }}</strong>
              <UiStatus kind="danger">{{ t(`check.${row.trouble}`) }}</UiStatus>
              <RouterLink :to="{ path: `/projects/${row.project_id}`, query: row.file_id ? { file: row.file_id } : {} }">
                {{ row.project }}
              </RouterLink>
            </template>
          </UiRows>
        </template>
      </template>
      <p v-else class="muted">{{ t('check.never') }}</p>
    </UiSection>

    <PoorerFiles />
  </template>
</template>

<style scoped>
.running {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--space-2) var(--space-4);
}

.running > [role='progressbar'] {
  grid-column: 1 / -1;
}

.path {
  overflow-wrap: anywhere;
}

.muted {
  font-size: var(--text-sm);
}
</style>
