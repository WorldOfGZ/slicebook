<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type InstanceSettings, type LogEntry, type LogLevel, unwrap } from '@/api/client';
import { saveText } from '@/browser';
import HelpTip from '@/components/HelpTip.vue';
import UiButton from '@/components/UiButton.vue';
import UiConfirm from '@/components/UiConfirm.vue';
import UiDialog from '@/components/UiDialog.vue';
import UiMenu from '@/components/UiMenu.vue';
import UiNotice from '@/components/UiNotice.vue';
import UiSecret from '@/components/UiSecret.vue';
import UiSection from '@/components/UiSection.vue';
import UiSelect from '@/components/UiSelect.vue';
import UiSetting from '@/components/UiSetting.vue';
import UiStatus from '@/components/UiStatus.vue';
import { useDates } from '@/i18n/format';
import { useSession } from '@/stores/session';

const PAGE = 50;
/** The form of the repository. The version is what people forget. */
const ISSUES = 'https://github.com/WorldOfGZ/slicebook/issues/new?template=bug.yml&version=';
const LEVELS: LogLevel[] = ['error', 'warning', 'info', 'debug'];
const KINDS = { error: 'danger', warning: 'warning', info: 'neutral', debug: 'neutral' } as const;

const { t } = useI18n();
const { instant } = useDates();
const session = useSession();

/** The lines, from the last one. "debug" shows all those that were written. */
const { busy, error, run } = useAction();
const lines = ref<LogEntry[]>();
const more = ref(false);
const shown = ref<LogLevel>('debug');
const filters = computed(() => [
  { value: 'debug' as const, label: t('logs.show_all') },
  { value: 'warning' as const, label: t('logs.show_warning') },
  { value: 'error' as const, label: t('logs.show_error') },
]);

async function read(before?: string): Promise<void> {
  const level = shown.value;
  await run(async () => {
    const query = { level, limit: PAGE, before };
    const page = await unwrap(api.GET('/api/v1/logs', { params: { query } }));
    // Another choice was made meanwhile.
    if (level !== shown.value) return;
    lines.value = before ? [...(lines.value ?? []), ...page] : page;
    more.value = page.length === PAGE;
  });
}
void read();
watch(shown, () => read());

/** What a line is about. A request is known by its address. */
function subject({ event, details }: LogEntry): string {
  return event === 'request' ? `${details.method} ${details.path}` : event;
}
function rest({ event, details }: LogEntry): string {
  return Object.entries(details)
    .filter(([name]) => event !== 'request' || !['method', 'path'].includes(name))
    .map(([name, value]) => `${name}=${value}`)
    .join('  ');
}

/** How much is written from now on. */
const switching = useAction();
const settings = ref<InstanceSettings>();
void switching.run(async () => {
  ({ settings: settings.value } = await unwrap(api.GET('/api/v1/settings')));
});
const levels = computed(() => LEVELS.map((value) => ({ value, label: t(`logs.level_${value}`) })));
const level = computed({
  get: () => settings.value?.log_level ?? 'info',
  set: (log_level: LogLevel) => {
    void switching.run(async () => {
      const { settings: known } = await unwrap(api.GET('/api/v1/settings'));
      settings.value = await unwrap(api.PUT('/api/v1/settings', { body: { ...known, log_level } }));
    });
  },
});

/** The text to share, seen before it goes anywhere. All of it: what leads to a problem matters too. */
const exporting = useAction();
const report = ref('');
async function prepare(): Promise<void> {
  await exporting.run(async () => {
    report.value = await unwrap(api.GET('/api/v1/logs/report', { parseAs: 'text' }));
  });
}
const save = () => saveText(`slicebook-logs-${new Date().toISOString().slice(0, 10)}.txt`, report.value);
const issue = computed(() => ISSUES + encodeURIComponent(session.version?.installed ?? ''));

const clearing = useAction();
const asking = ref(false);
async function clear(): Promise<void> {
  const done = await clearing.run(() => unwrap(api.DELETE('/api/v1/logs')));
  if (!done) return;
  asking.value = false;
  await read();
}
const menu = computed(() => [{ label: t('logs.clear'), danger: true, act: () => (asking.value = true) }]);
</script>

<template>
  <UiSection :title="t('logs.title')" :text="t('logs.text')">
    <template #menu><UiMenu :label="t('logs.menu')" :items="menu" /></template>
    <template #action>
      <UiButton variant="primary" :busy="exporting.busy.value" @click="prepare">{{ t('logs.export') }}</UiButton>
    </template>
    <UiNotice v-if="exporting.error.value" kind="danger">{{ t(`errors.${exporting.error.value}`) }}</UiNotice>

    <UiSetting v-if="settings" class="detail" :name="t('logs.detail')" :error="switching.error.value">
      <template #help><HelpTip topic="log_level" :subject="t('logs.detail')" /></template>
      {{ t(`logs.writes_${level}`) }}
      <template #actions>
        <UiSelect v-model="level" :label="t('logs.detail')" :options="levels" bare />
      </template>
    </UiSetting>

    <div class="bar">
      <UiSelect v-model="shown" class="filter" :label="t('logs.show')" :options="filters" bare />
      <UiButton :busy="busy" @click="read()">{{ t('logs.refresh') }}</UiButton>
    </div>
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <p v-if="lines?.length === 0" class="muted">{{ t(shown === 'debug' ? 'logs.empty' : 'logs.none_serious') }}</p>
    <ol v-else-if="lines">
      <li v-for="line in lines" :key="line.id">
        <time class="muted" :datetime="line.at">{{ instant(line.at) }}</time>
        <UiStatus :kind="KINDS[line.level]">{{ t(`logs.is_${line.level}`) }}</UiStatus>
        <!-- Written by the program, like the logs of the container -->
        <div class="said">
          <strong lang="en">{{ subject(line) }}</strong>
          <code v-if="rest(line)">{{ rest(line) }}</code>
          <details v-if="line.trace">
            <summary>{{ t('logs.trace') }}</summary>
            <pre lang="en">{{ line.trace }}</pre>
          </details>
        </div>
      </li>
    </ol>
    <div v-if="more">
      <UiButton :busy="busy" @click="read(lines?.at(-1)?.id)">{{ t('logs.older') }}</UiButton>
    </div>
  </UiSection>

  <UiDialog
    :open="!!report"
    :title="t('logs.export_title')"
    :text="t('logs.export_text')"
    wide
    @update:open="report = ''"
  >
    <UiSecret class="report" :label="t('logs.content')" :value="report" :lines="14" />
    <p class="muted">{{ t('logs.issue_hint') }}</p>
    <template #actions>
      <UiButton :href="issue" target="_blank" rel="noopener noreferrer">{{ t('logs.issue') }}</UiButton>
      <UiButton variant="primary" @click="save">{{ t('common.download') }}</UiButton>
    </template>
  </UiDialog>
  <UiConfirm
    v-model:open="asking"
    :title="t('logs.clear')"
    :text="t('logs.clear_text')"
    :action="t('logs.clear')"
    :busy="clearing.busy.value"
    :error="clearing.error.value"
    @confirm="clear"
  />
</template>

<style scoped>
.detail {
  border-bottom: 1px solid var(--line);
}

.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.filter {
  flex: 0 1 16rem;
  min-width: 10rem;
}

ol {
  display: grid;
  margin: 0;
  padding: 0;
  border-bottom: 1px solid var(--line);
  list-style: none;
}

/* On a phone: when and how serious, then what. */
li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: var(--space-1) var(--space-4);
  padding-block: var(--space-3);
  border-top: 1px solid var(--line);
  font-size: var(--text-sm);
}

time {
  font-variant-numeric: tabular-nums;
}

.said {
  display: grid;
  grid-column: 1 / -1;
  gap: var(--space-1);
  min-width: 0;
  overflow-wrap: anywhere;
}

code,
pre {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

code {
  white-space: pre-wrap;
}

pre {
  margin: var(--space-2) 0 0;
  white-space: pre-wrap;
}

summary {
  width: fit-content;
  cursor: pointer;
}

.report {
  max-width: none;
}

@media (width >= 64rem) {
  li {
    grid-template-columns: 10rem 8rem minmax(0, 1fr);
  }

  .said {
    grid-column: auto;
  }
}
</style>
