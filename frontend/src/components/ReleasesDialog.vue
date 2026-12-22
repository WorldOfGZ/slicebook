<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';

import { useAction } from '@/api/action';
import { api, type Release, type Updates, unwrap } from '@/api/client';
import { useDates } from '@/i18n/format';
import { usePreferences } from '@/stores/preferences';
import { isDevelopment } from '@/updates';

import MarkdownText from './MarkdownText.vue';
import UiBand from './UiBand.vue';
import UiButton from './UiButton.vue';
import UiDialog from './UiDialog.vue';
import UiNotice from './UiNotice.vue';
import UiSecret from './UiSecret.vue';

/**
 * What changed: the versions that can be installed, or the one in use and those before it. What has
 * to be done before updating comes first, whatever the version it comes from.
 */
const open = defineModel<boolean>('open', { required: true });
const { t } = useI18n();
const { day } = useDates();
const preferences = usePreferences();
const { error, run } = useAction();

const COMMAND = 'docker compose pull && docker compose up -d';

const known = ref<Updates>();
const picked = ref<string>();
watch(
  open,
  async (now) => {
    if (!now) return;
    picked.value = undefined;
    await run(async () => {
      known.value = await unwrap(api.GET('/api/v1/updates'));
      preferences.setNews(known.value.available ?? known.value.installed);
    });
  },
  { immediate: true },
);

/** The oldest first, up to the one in use when there is something newer. */
const versions = computed<Release[]>(() => {
  if (!known.value) return [];
  const { available, installed, notes, releases } = known.value;
  return (available ? [...releases, ...notes.filter(({ version }) => version === installed)] : notes).toReversed();
});
const shown = computed(() => versions.value.find(({ version }) => version === picked.value) ?? versions.value.at(-1));
const before = computed(() =>
  (known.value?.releases ?? []).flatMap(({ version, breaking }) => breaking.map((text) => ({ version, text }))),
);

const title = computed(() => {
  if (!known.value) return t('updates.whats_new');
  const { available, installed } = known.value;
  if (available) return t('updates.title', { version: available });
  return isDevelopment(installed) ? t('updates.news_development') : t('updates.news_title', { version: installed });
});
const text = computed(() => {
  const { available, installed = '', releases = [] } = known.value ?? {};
  return available && releases.length ? t('updates.behind', { n: releases.length, installed }, releases.length) : undefined;
});
const nameOf = (version: string) =>
  isDevelopment(version) ? t('updates.development') : t('updates.version', { version });
const asList = (entries: readonly string[]) => entries.map((one) => `- ${one}`).join('\n');
</script>

<template>
  <UiDialog v-model:open="open" :title="title" :text="text" wide>
    <UiNotice v-if="error" kind="danger">{{ t(`errors.${error}`) }}</UiNotice>
    <template v-if="known">
      <section v-if="known.available && before.length" class="before">
        <h3>{{ t('updates.before') }}</h3>
        <!-- The changelog is only written in English. -->
        <ul lang="en">
          <li v-for="one in before" :key="one.text">
            <MarkdownText :text="one.text" />
            <span class="tag">{{ one.version }}</span>
          </li>
        </ul>
      </section>

      <UiBand
        v-if="versions.length > 1"
        v-slot="{ item }"
        class="band"
        :label="t('updates.versions')"
        :items="versions"
        :key-of="({ version }) => version"
        :current="shown?.version"
        @select="picked = $event.version"
      >
        <strong>{{ nameOf(item.version) }}</strong>
        <span class="muted">
          {{ item.version === known.installed ? t('updates.installed') : item.date && day(item.date) }}
        </span>
        <span v-if="item.breaking.length" class="tag danger">{{ t('updates.breaking') }}</span>
      </UiBand>

      <div v-if="shown" class="changes">
        <!-- Already said above, for those that can be installed -->
        <section
          v-if="shown.breaking.length && (!known.available || shown.version === known.installed)"
          class="before whole"
        >
          <h3>{{ t('updates.breaking') }}</h3>
          <MarkdownText lang="en" :text="asList(shown.breaking)" />
        </section>
        <section v-if="shown.features.length">
          <h3>{{ t('updates.features') }}</h3>
          <MarkdownText lang="en" :text="asList(shown.features)" />
        </section>
        <section v-if="shown.fixes.length">
          <h3>{{ t('updates.fixes') }}</h3>
          <MarkdownText lang="en" :text="asList(shown.fixes)" />
        </section>
      </div>
      <p v-if="known.available ? !known.releases.length : !shown" class="muted">{{ t('updates.no_details') }}</p>

      <div v-if="known.available" class="update">
        <UiSecret :label="t('updates.command')" :value="COMMAND" inline />
        <UiButton v-if="known.page" :href="known.page" target="_blank" rel="noopener noreferrer">
          {{ t('updates.page') }}
        </UiButton>
      </div>
    </template>
  </UiDialog>
</template>

<style scoped>
h3 {
  font-size: var(--text-md);
}

section {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: var(--space-2);
}

.before {
  padding-left: var(--space-4);
  border-left: 6px solid var(--danger);
}

.before h3 {
  color: var(--danger);
  font-size: var(--text-lg);
}

ul {
  display: grid;
  gap: var(--space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

li {
  display: flex;
  align-items: baseline;
  gap: var(--space-3);
}

.tag {
  flex: none;
  justify-self: start;
  padding-inline: var(--space-2);
  border: 1px solid var(--line-control);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
}

.tag.danger {
  border-color: var(--danger);
  color: var(--danger);
  font-weight: var(--weight-strong);
}

/* From one edge of the window to the other */
.band {
  --band: var(--surface-page);

  margin-inline: calc(var(--space-4) * -1);
  padding-inline: var(--space-4);
}

.changes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(20rem, 100%), 1fr));
  gap: var(--space-6) var(--space-10);
}

.whole {
  grid-column: 1 / -1;
}

.changes :deep(ul) {
  display: grid;
  gap: var(--space-2);
}

.update {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: var(--space-3);
}

.update > .secret {
  flex: 0 1 34rem;
}

@media (width >= 40rem) {
  .band {
    margin-inline: calc(var(--space-6) * -1);
    padding-inline: var(--space-6);
  }
}
</style>
